"""
loader.py : charge les données du module Mélange depuis des fichiers.

Formats acceptés (le cahier des charges exige un chargement dynamique) :
  * JSON  : un fichier unique au format de `BlendingInput`
  * CSV   : deux fichiers, `sources.csv` et `products.csv`
  * Excel : un classeur avec les feuilles `sources`, `products` et, en option,
            `params`

Le loader ne résout rien : il renvoie un `BlendingInput` validé, ou lève une
`DataLoadError` dont les messages sont lisibles par un utilisateur (ligne et
colonne en cause), pour que la page puisse les afficher telles quelles.

Utilisation :
    from modules.blending.loader import load_input
    inp = load_input("data/sources.csv", "data/products.csv")
    inp = load_input("data/donnees.xlsx")
    inp = load_input("data/sample_input.json", shortage_penalty=8.0)

Pour des fichiers téléversés dans une page (objets fichier, sans extension
connue), appeler directement `load_csv` ou `load_excel`.

Dépendances : pandas ; openpyxl pour les fichiers .xlsx
"""

from __future__ import annotations

from pathlib import Path
from typing import IO, Union

import pandas as pd
from pydantic import ValidationError

try:  # exécution comme package (modules.blending.loader)
    from .schema import BlendingInput, Params, Product, Source
except ImportError:  # exécution à plat (dossier simple)
    from schema import BlendingInput, Params, Product, Source

FileSource = Union[str, Path, IO]

# --- Colonnes attendues ----------------------------------------------------
SOURCE_REQUIRED = ["id", "available_l", "cost", "fat", "protein", "age_class"]
PRODUCT_REQUIRED = ["id", "demand_l"]
PRODUCT_OPTIONAL = ["fat_min", "fat_max", "protein_min", "allowed_age"]
NUMERIC_COLUMNS = {
    "available_l", "cost", "fat", "protein",
    "demand_l", "fat_min", "fat_max", "protein_min",
}
UPPERCASE_COLUMNS = {"age_class", "allowed_age"}

SHEET_ALIASES = {
    "sources": ("sources",),
    "products": ("products", "produits"),
    "params": ("params", "parametres", "paramètres"),
}


class DataLoadError(ValueError):
    """Erreur de chargement des données, avec des messages lisibles.

    `problems` contient un message par problème détecté (tous sont remontés
    d'un coup, pour que l'utilisateur corrige son fichier en une fois).
    """

    def __init__(self, problems: str | list[str]):
        self.problems = [problems] if isinstance(problems, str) else list(problems)
        super().__init__("\n".join(self.problems))


# ---------------------------------------------------------------------------
# Outils internes
# ---------------------------------------------------------------------------


def _clean_cell(column: str, value) -> str | None:
    """Nettoie une cellule. Renvoie None si elle est vide (le défaut du
    schéma s'appliquera alors, ou l'erreur 'valeur manquante')."""
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return None
    text = str(value).strip()
    if text == "" or text.lower() in ("nan", "none", "null"):
        return None
    if column in NUMERIC_COLUMNS:
        # Excel/CSV français : virgule décimale et espaces entre les milliers
        text = text.replace("\u00a0", "").replace(" ", "").replace(",", ".")
    elif column in UPPERCASE_COLUMNS:
        text = text.upper()
    return text


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower().replace(" ", "_") for c in df.columns]
    return df.reset_index(drop=True)


def _format_errors(label: str, line: int | None, err: ValidationError) -> list[str]:
    """Transforme une ValidationError pydantic en messages lisibles."""
    where = f"{label}, ligne {line}" if line is not None else label
    messages = []
    for item in err.errors():
        column = ".".join(str(p) for p in item["loc"])
        if item["type"] == "missing":
            detail = "valeur manquante"
        else:
            detail = item["msg"].removeprefix("Value error, ")
        prefix = f"{where}, colonne '{column}'" if column else where
        messages.append(f"{prefix} : {detail}")
    return messages


def _rows_to_models(df: pd.DataFrame, label: str, model_cls, required: list[str],
                    optional: list[str]):
    """Convertit un tableau en liste de `Source` ou `Product` validés."""
    df = _normalize_columns(df)
    allowed = set(required) | set(optional)

    problems: list[str] = []
    missing = [c for c in required if c not in df.columns]
    if missing:
        problems.append(
            f"{label} : colonne(s) manquante(s) {missing}. "
            f"Colonnes attendues : {required + optional}"
        )
    unknown = [c for c in df.columns if c not in allowed]
    if unknown:
        problems.append(
            f"{label} : colonne(s) inconnue(s) {unknown}. "
            f"Colonnes autorisées : {sorted(allowed)}"
        )
    if problems:
        raise DataLoadError(problems)

    models = []
    for index, row in df.iterrows():
        record = {col: _clean_cell(col, row[col]) for col in df.columns}
        if all(v is None for v in record.values()):
            continue  # ligne entièrement vide (fréquent dans Excel)
        record = {k: v for k, v in record.items() if v is not None}
        line = index + 2  # ligne 1 = en-têtes
        try:
            models.append(model_cls.model_validate(record))
        except ValidationError as err:
            problems.extend(_format_errors(label, line, err))

    if not problems and not models:
        problems.append(f"{label} : aucune ligne de données.")
    if problems:
        raise DataLoadError(problems)
    return models


def _make_params(shortage_penalty: float | None) -> Params:
    if shortage_penalty is None:
        return Params()
    try:
        return Params(shortage_penalty=shortage_penalty)
    except ValidationError as err:
        raise DataLoadError(_format_errors("params", None, err)) from err


def _assemble(sources: list[Source], products: list[Product], params: Params) -> BlendingInput:
    """Construit l'entrée finale (vérifie les identifiants dupliqués, etc.)."""
    try:
        return BlendingInput(sources=sources, products=products, params=params)
    except ValidationError as err:
        raise DataLoadError(_format_errors("données", None, err)) from err


def _params_from_table(df: pd.DataFrame) -> Params:
    """Feuille 'params' d'un classeur Excel : colonnes `param` et `value`."""
    df = _normalize_columns(df)
    if not {"param", "value"} <= set(df.columns):
        raise DataLoadError(
            "params : la feuille doit avoir les colonnes 'param' et 'value'."
        )
    values: dict[str, float] = {}
    problems: list[str] = []
    for index, row in df.iterrows():
        name = _clean_cell("param", row["param"])
        raw = _clean_cell("available_l", row["value"])  # nettoyage numérique
        if name is None:
            continue
        if name != "shortage_penalty":
            problems.append(f"params, ligne {index + 2} : paramètre inconnu '{name}'")
            continue
        try:
            values[name] = float(raw)
        except (TypeError, ValueError):
            problems.append(f"params, ligne {index + 2} : valeur non numérique '{row['value']}'")
    if problems:
        raise DataLoadError(problems)
    return _make_params(values.get("shortage_penalty"))


# ---------------------------------------------------------------------------
# Fonctions publiques
# ---------------------------------------------------------------------------


def load_json(path: FileSource, shortage_penalty: float | None = None) -> BlendingInput:
    """Charge un fichier JSON au format `BlendingInput`."""
    try:
        if hasattr(path, "read"):
            content = path.read()
            text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
        else:
            text = Path(path).read_text(encoding="utf-8-sig")
    except FileNotFoundError as err:
        raise DataLoadError(f"Fichier introuvable : {path}") from err

    try:
        inp = BlendingInput.model_validate_json(text)
    except ValidationError as err:
        raise DataLoadError(_format_errors("JSON", None, err)) from err

    if shortage_penalty is not None:
        inp = _assemble(inp.sources, inp.products, _make_params(shortage_penalty))
    return inp


def load_csv(sources_file: FileSource, products_file: FileSource,
             shortage_penalty: float | None = None) -> BlendingInput:
    """Charge `sources.csv` et `products.csv`.

    Gère les séparateurs `,` et `;` (détection automatique), la virgule
    décimale (3,5) et l'encodage UTF-8 avec ou sans BOM (export Excel).
    `allowed_age` s'écrit par exemple `P1|P2`.
    """

    def read(file: FileSource, label: str) -> pd.DataFrame:
        try:
            return pd.read_csv(file, sep=None, engine="python", dtype=str,
                               encoding="utf-8-sig")
        except FileNotFoundError as err:
            raise DataLoadError(f"{label} : fichier introuvable : {file}") from err
        except pd.errors.EmptyDataError as err:
            raise DataLoadError(f"{label} : le fichier est vide.") from err

    sources = _rows_to_models(read(sources_file, "sources"), "sources", Source,
                              SOURCE_REQUIRED, [])
    products = _rows_to_models(read(products_file, "products"), "products", Product,
                               PRODUCT_REQUIRED, PRODUCT_OPTIONAL)
    return _assemble(sources, products, _make_params(shortage_penalty))


def load_excel(file: FileSource, shortage_penalty: float | None = None) -> BlendingInput:
    """Charge un classeur Excel : feuilles `sources`, `products` (ou `produits`)
    et, en option, `params` (colonnes `param`, `value`)."""
    try:
        sheets = pd.read_excel(file, sheet_name=None, dtype=str)
    except FileNotFoundError as err:
        raise DataLoadError(f"Fichier introuvable : {file}") from err
    except ImportError as err:
        raise DataLoadError(
            "La lecture d'Excel demande openpyxl : pip install openpyxl"
        ) from err

    by_name = {str(name).strip().lower(): df for name, df in sheets.items()}

    def find(kind: str, required: bool = True):
        for alias in SHEET_ALIASES[kind]:
            if alias in by_name:
                return by_name[alias]
        if required:
            raise DataLoadError(
                f"Feuille '{SHEET_ALIASES[kind][0]}' introuvable. "
                f"Feuilles présentes : {list(sheets)}"
            )
        return None

    sources = _rows_to_models(find("sources"), "sources", Source, SOURCE_REQUIRED, [])
    products = _rows_to_models(find("products"), "products", Product,
                               PRODUCT_REQUIRED, PRODUCT_OPTIONAL)

    params_df = find("params", required=False)
    if shortage_penalty is not None:
        params = _make_params(shortage_penalty)
    elif params_df is not None:
        params = _params_from_table(params_df)
    else:
        params = Params()
    return _assemble(sources, products, params)


def load_input(*files: FileSource, shortage_penalty: float | None = None) -> BlendingInput:
    """Point d'entrée unique, selon l'extension :

        load_input("data.json")
        load_input("data.xlsx")
        load_input("sources.csv", "products.csv")
    """
    if len(files) == 1:
        suffix = Path(str(files[0])).suffix.lower()
        if suffix == ".json":
            return load_json(files[0], shortage_penalty)
        if suffix in (".xlsx", ".xlsm", ".xls"):
            return load_excel(files[0], shortage_penalty)
    if len(files) == 2 and all(
        Path(str(f)).suffix.lower() in (".csv", ".txt") for f in files
    ):
        return load_csv(files[0], files[1], shortage_penalty)
    raise DataLoadError(
        "Formats acceptés : un fichier .json, un fichier .xlsx, "
        "ou deux fichiers .csv (sources puis products)."
    )

# Ajouté à l'intégration : api.py (route POST /blending/upload) importe cette
# fonction, mais elle n'existait pas, ce qui empêchait l'API de démarrer.
def load_uploaded(contents: dict[str, bytes],
                  shortage_penalty: float | None = None) -> BlendingInput:
    """Convertit des fichiers téléversés {nom: octets} en `BlendingInput`.

    - un fichier .json, ou un fichier .xlsx
    - deux fichiers .csv : le nom contient « source » pour les sources et
      « product » / « produit » pour les produits (sinon : 1er = sources).
    """
    from io import BytesIO

    items = list(contents.items())
    suffixes = [Path(name).suffix.lower() for name, _ in items]

    if len(items) == 1 and suffixes[0] == ".json":
        return load_json(BytesIO(items[0][1]), shortage_penalty)
    if len(items) == 1 and suffixes[0] in (".xlsx", ".xlsm", ".xls"):
        return load_excel(BytesIO(items[0][1]), shortage_penalty)
    if len(items) == 2 and all(s in (".csv", ".txt") for s in suffixes):
        def is_product(name: str) -> bool:
            n = name.lower()
            return "product" in n or "produit" in n
        if is_product(items[0][0]) and not is_product(items[1][0]):
            items.reverse()
        return load_csv(BytesIO(items[0][1]), BytesIO(items[1][1]), shortage_penalty)
    raise DataLoadError(
        "Formats acceptés : un fichier .json, un fichier .xlsx, "
        "ou deux fichiers .csv (sources puis products)."
    )
