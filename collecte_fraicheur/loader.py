"""Chargement des données : JSON (entrée complète), CSV (fermes) ou Excel (feuille « fermes »
et feuille optionnelle « parametres » : section, champ, valeur).

Colonnes en français ou en anglais, heures en 05:30 ou 5.5. Les paramètres absents viennent
de l'exemple. Renvoie un CollectionInput validé ou lève une DataLoadError (ligne et colonne).
"""
from __future__ import annotations

import io
import json
from pathlib import Path
from typing import IO, Optional, Union

import pandas as pd
from pydantic import ValidationError

from .schema import CollectionInput

SAMPLE_PATH = Path(__file__).resolve().parent / "data" / "sample_input.json"
FileSource = Union[str, Path, IO]

ALIASES = {
    "id": ("id", "ferme", "farm", "code"),
    "name": ("name", "nom"),
    "x": ("x", "x_km"),
    "y": ("y", "y_km"),
    "litres": ("litres", "litre", "quantite", "quantité", "volume", "litres_l", "lait"),
    "ready_time": ("ready_time", "traite", "fin_traite", "heure_traite", "fin_de_traite"),
    "latest_pickup": ("latest_pickup", "limite", "collecte_avant", "au_plus_tard"),
    "purchase_price": ("purchase_price", "prix", "prix_achat"),
    "fat": ("fat", "mg", "matiere_grasse", "matière_grasse"),
    "protein": ("protein", "proteines", "protéines", "proteine"),
}
REQUIRED = ("id", "x", "y", "litres", "ready_time")
FARM_SHEETS = ("fermes", "farms", "ferme")
PARAM_SHEETS = ("parametres", "paramètres", "params")


class DataLoadError(ValueError):
    def __init__(self, message: str, problems: Optional[list[str]] = None):
        super().__init__(message)
        self.problems = problems or [message]


def _norm(col: str) -> str:
    return str(col).strip().lower().replace(" ", "_").replace("-", "_")


def _validation_problems(err: ValidationError) -> list[str]:
    out = []
    for e in err.errors():
        loc = " > ".join(str(p) for p in e["loc"])
        out.append(f"{loc} : {e['msg']}")
    return out


def sample_input() -> CollectionInput:
    return load_json(SAMPLE_PATH)


def load_json(src: Union[FileSource, bytes]) -> CollectionInput:
    try:
        if isinstance(src, (bytes, bytearray)):
            raw = json.loads(src.decode("utf-8-sig"))
        elif isinstance(src, (str, Path)):
            raw = json.loads(Path(src).read_text(encoding="utf-8-sig"))
        else:
            raw = json.load(src)
    except (OSError, json.JSONDecodeError) as e:
        raise DataLoadError(f"JSON illisible : {e}") from e
    try:
        return CollectionInput.model_validate(raw)
    except ValidationError as e:
        raise DataLoadError("Données JSON invalides.", _validation_problems(e)) from e


def farms_from_frame(df: pd.DataFrame) -> list[dict]:
    """Tableau (CSV ou feuille Excel) -> liste de fermes (dictionnaires)."""
    df = df.dropna(how="all")
    rename, problems = {}, []
    cols = {_norm(c): c for c in df.columns}
    for field, names in ALIASES.items():
        hit = next((cols[n] for n in names if n in cols), None)
        if hit is not None:
            rename[hit] = field
    missing = [f for f in REQUIRED if f not in rename.values()]
    if missing:
        raise DataLoadError(f"Colonnes manquantes : {missing}. Colonnes trouvées : {list(df.columns)}")
    df = df.rename(columns=rename)[list(rename.values())]
    farms = []
    for n, row in df.iterrows():
        rec = {k: (None if pd.isna(v) else v) for k, v in row.items()}
        rec["id"] = str(rec["id"]).strip()
        if rec.get("name") is None:
            rec.pop("name", None)
        for k in ("ready_time", "latest_pickup"):     # Excel peut donner un objet time
            v = rec.get(k)
            if hasattr(v, "hour") and hasattr(v, "minute"):
                rec[k] = v.hour + v.minute / 60
        farms.append({k: v for k, v in rec.items() if v is not None})
        for k in ("x", "y", "litres"):
            try:
                float(rec[k])
            except (TypeError, ValueError):
                problems.append(f"Ligne {n + 2}, colonne {k} : valeur non numérique {rec.get(k)!r}")
    if problems:
        raise DataLoadError("Valeurs invalides dans le tableau des fermes.", problems)
    return farms


def _with_base(farms: list[dict], base: Optional[CollectionInput], params: Optional[pd.DataFrame] = None):
    data = (base or sample_input()).model_dump()
    data["farms"] = farms
    data["road"]["distances"] = None          # les distances de l'exemple ne valent pas pour d'autres fermes
    if params is not None:
        p = params.dropna(how="all")
        p.columns = [_norm(c) for c in p.columns]
        if not {"section", "champ", "valeur"} <= set(p.columns):
            raise DataLoadError("La feuille 'parametres' doit avoir les colonnes : section, champ, valeur.")
        for _, row in p.iterrows():
            sec, fld, val = str(row["section"]).strip(), str(row["champ"]).strip(), row["valeur"]
            if sec not in data or not isinstance(data[sec], dict):
                raise DataLoadError(f"Section inconnue dans 'parametres' : {sec!r}")
            data[sec][fld] = None if pd.isna(val) else val
    try:
        return CollectionInput.model_validate(data)
    except ValidationError as e:
        raise DataLoadError("Données invalides.", _validation_problems(e)) from e


def load_csv(src: FileSource, base: Optional[CollectionInput] = None) -> CollectionInput:
    try:
        df = pd.read_csv(src, sep=None, engine="python", encoding="utf-8-sig")
    except Exception as e:  # noqa: BLE001  (pandas lève des exceptions variées)
        raise DataLoadError(f"CSV illisible : {e}") from e
    return _with_base(farms_from_frame(df), base)


def load_excel(src: FileSource, base: Optional[CollectionInput] = None) -> CollectionInput:
    try:
        sheets = pd.read_excel(src, sheet_name=None)
    except Exception as e:  # noqa: BLE001
        raise DataLoadError(f"Classeur Excel illisible : {e}") from e
    by_name = {_norm(n): df for n, df in sheets.items()}
    farms_df = next((by_name[n] for n in FARM_SHEETS if n in by_name), None)
    if farms_df is None:
        farms_df = next(iter(sheets.values()))   # à défaut : la première feuille
    params_df = next((by_name[n] for n in PARAM_SHEETS if n in by_name), None)
    return _with_base(farms_from_frame(farms_df), base, params_df)


def load_input(path: Union[str, Path], base: Optional[CollectionInput] = None) -> CollectionInput:
    ext = Path(path).suffix.lower()
    if ext == ".json":
        return load_json(path)
    if ext == ".csv":
        return load_csv(path, base)
    if ext in (".xlsx", ".xls"):
        return load_excel(path, base)
    raise DataLoadError(f"Format non reconnu : {ext} (attendu .json, .csv ou .xlsx)")


def load_uploaded(filename: str, content: bytes, base: Optional[CollectionInput] = None) -> CollectionInput:
    """Pour l'API : fichier téléversé (nom + octets)."""
    ext = Path(filename or "").suffix.lower()
    if ext == ".json":
        return load_json(content)
    if ext == ".csv":
        return load_csv(io.BytesIO(content), base)
    if ext in (".xlsx", ".xls"):
        return load_excel(io.BytesIO(content), base)
    raise DataLoadError(f"Format non reconnu : {filename!r} (attendu .json, .csv ou .xlsx)")
