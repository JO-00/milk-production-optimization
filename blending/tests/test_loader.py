"""Tests du loader (CSV, Excel, JSON, erreurs lisibles)."""

from pathlib import Path

import pandas as pd
import pytest

try:
    from loader import DataLoadError, load_csv, load_excel, load_input, load_json
    from solver import solve
except ImportError:
    from loader import DataLoadError, load_csv, load_excel, load_input, load_json
    from solver import solve


def data_dir() -> Path:
    here = Path(__file__).resolve().parent
    for folder in (here, here.parent):
        if (folder / "data" / "sample_input.json").exists():
            return folder / "data"
    raise FileNotFoundError("dossier data/ introuvable")


SOURCES = "id,available_l,cost,fat,protein,age_class\nA,1000,0.9,3.5,3.0,P1\n"
PRODUCTS = "id,demand_l\np,500\n"


def write(tmp_path, name, text):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_csv_gives_same_input_as_json():
    d = data_dir()
    from_csv = load_input(d / "sources.csv", d / "products.csv")
    from_json = load_input(d / "sample_input.json")
    assert from_csv == from_json


def test_loaded_data_can_be_solved():
    d = data_dir()
    out = solve(load_input(d / "sources.csv", d / "products.csv"))
    assert out.status == "optimal"
    assert out.total_cost == pytest.approx(6650)


def test_semicolon_and_decimal_comma(tmp_path):
    """Export Excel français : séparateur ';' et virgule décimale."""
    s = write(tmp_path, "s.csv", "id;available_l;cost;fat;protein;age_class\nA;1 000;0,95;3,8;3,3;p1\n")
    p = write(tmp_path, "p.csv", "id;demand_l;fat_min;allowed_age\nb;500;3,5;P1\n")
    inp = load_csv(s, p)
    assert inp.sources[0].available_l == 1000
    assert inp.sources[0].cost == 0.95
    assert inp.sources[0].age_class == "P1"        # mis en majuscules
    assert inp.products[0].fat_min == 3.5


def test_utf8_bom_is_accepted(tmp_path):
    s = tmp_path / "s.csv"
    s.write_bytes(b"\xef\xbb\xbf" + SOURCES.encode())
    p = write(tmp_path, "p.csv", PRODUCTS)
    assert load_csv(s, p).sources[0].id == "A"


def test_blank_optional_cells_use_defaults(tmp_path):
    s = write(tmp_path, "s.csv", SOURCES)
    p = write(tmp_path, "p.csv", "id,demand_l,fat_min,fat_max,protein_min,allowed_age\np,500,,,,\n")
    prod = load_csv(s, p).products[0]
    assert (prod.fat_min, prod.fat_max, prod.protein_min) == (0.0, 100.0, 0.0)
    assert prod.allowed_age == ["P1", "P2", "P3"]


def test_empty_rows_are_ignored(tmp_path):
    s = write(tmp_path, "s.csv", SOURCES + ",,,,,\n")
    p = write(tmp_path, "p.csv", PRODUCTS)
    assert len(load_csv(s, p).sources) == 1


def test_missing_column_message(tmp_path):
    s = write(tmp_path, "s.csv", "id,available_l,cost,fat,age_class\nA,1000,0.9,3.5,P1\n")
    p = write(tmp_path, "p.csv", PRODUCTS)
    with pytest.raises(DataLoadError) as exc:
        load_csv(s, p)
    assert "protein" in str(exc.value) and "manquante" in str(exc.value)


def test_unknown_column_message(tmp_path):
    s = write(tmp_path, "s.csv", "id,available_l,cost,fat,protein,age_class,couleur\nA,1000,0.9,3.5,3.0,P1,blanc\n")
    p = write(tmp_path, "p.csv", PRODUCTS)
    with pytest.raises(DataLoadError) as exc:
        load_csv(s, p)
    assert "couleur" in str(exc.value)


def test_error_points_to_line_and_column(tmp_path):
    s = write(tmp_path, "s.csv",
              "id,available_l,cost,fat,protein,age_class\n"
              "A,1000,0.9,3.5,3.0,P1\n"
              "B,-5,0.9,3.5,3.0,P1\n"        # ligne 3 : volume négatif
              "C,1000,0.9,3.5,3.0,P9\n")      # ligne 4 : classe d'âge invalide
    p = write(tmp_path, "p.csv", PRODUCTS)
    with pytest.raises(DataLoadError) as exc:
        load_csv(s, p)
    msg = str(exc.value)
    assert "ligne 3" in msg and "available_l" in msg
    assert "ligne 4" in msg and "age_class" in msg
    assert len(exc.value.problems) == 2            # tous les problèmes d'un coup


def test_non_numeric_value(tmp_path):
    s = write(tmp_path, "s.csv", "id,available_l,cost,fat,protein,age_class\nA,beaucoup,0.9,3.5,3.0,P1\n")
    p = write(tmp_path, "p.csv", PRODUCTS)
    with pytest.raises(DataLoadError) as exc:
        load_csv(s, p)
    assert "ligne 2" in str(exc.value) and "available_l" in str(exc.value)


def test_duplicate_ids(tmp_path):
    s = write(tmp_path, "s.csv", SOURCES + "A,500,0.9,3.5,3.0,P1\n")
    p = write(tmp_path, "p.csv", PRODUCTS)
    with pytest.raises(DataLoadError) as exc:
        load_csv(s, p)
    assert "dupliqu" in str(exc.value)


def test_missing_file():
    with pytest.raises(DataLoadError):
        load_input("nexiste_pas.json")
    with pytest.raises(DataLoadError):
        load_csv("nexiste_pas.csv", "autre.csv")


def test_unsupported_format():
    with pytest.raises(DataLoadError):
        load_input("donnees.pdf")


def test_json_errors_are_readable(tmp_path):
    bad = write(tmp_path, "bad.json", "{ pas du json")
    with pytest.raises(DataLoadError):
        load_json(bad)


def test_shortage_penalty_override():
    d = data_dir()
    inp = load_input(d / "sample_input.json", shortage_penalty=9.0)
    assert inp.params.shortage_penalty == 9.0
    inp = load_input(d / "sources.csv", d / "products.csv", shortage_penalty=7.5)
    assert inp.params.shortage_penalty == 7.5


def test_excel_with_params_sheet(tmp_path):
    d = data_dir()
    path = tmp_path / "donnees.xlsx"
    with pd.ExcelWriter(path) as xl:
        pd.read_csv(d / "sources.csv").to_excel(xl, sheet_name="Sources", index=False)
        pd.read_csv(d / "products.csv").to_excel(xl, sheet_name="Produits", index=False)
        pd.DataFrame({"param": ["shortage_penalty"], "value": [8]}).to_excel(
            xl, sheet_name="Params", index=False)
    inp = load_input(path)
    assert len(inp.sources) == 4 and len(inp.products) == 3
    assert inp.params.shortage_penalty == 8
    assert inp.products[1].allowed_age == ["P1", "P2"]


def test_excel_missing_sheet(tmp_path):
    path = tmp_path / "x.xlsx"
    pd.read_csv(data_dir() / "sources.csv").to_excel(path, sheet_name="sources", index=False)
    with pytest.raises(DataLoadError) as exc:
        load_excel(path)
    assert "products" in str(exc.value)


def test_file_like_objects_are_accepted():
    """Cas d'une page qui reçoit des fichiers téléversés (objets fichier)."""
    d = data_dir()
    with open(d / "sources.csv", "rb") as fs, open(d / "products.csv", "rb") as fp:
        inp = load_csv(fs, fp)
    assert len(inp.sources) == 4