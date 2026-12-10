"""Chargement des fichiers, branchement avec le module mélange, routes de l'API."""
import io
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from collecte_fraicheur.api import app
from collecte_fraicheur.loader import DataLoadError, load_csv, load_input, load_uploaded
from collecte_fraicheur.solver import solve
from collecte_fraicheur.tests.helpers import make

DATA = Path(__file__).resolve().parents[1] / "data"
client = TestClient(app)


def test_csv_en_francais_et_heures():
    csv = "ferme,x,y,quantite,traite,mg\nA,1,2,1500,05:30,3.8\nB,3,4,900,6.25,\n"
    inp = load_csv(io.StringIO(csv))
    assert [f.id for f in inp.farms] == ["A", "B"]
    assert inp.farms[0].ready_time == pytest.approx(5.5)
    assert inp.farms[1].ready_time == pytest.approx(6.25)
    assert inp.farms[0].fat == pytest.approx(3.8)


def test_csv_colonne_manquante():
    with pytest.raises(DataLoadError, match="Colonnes manquantes"):
        load_csv(io.StringIO("id,x,y\nA,1,2\n"))


def test_fichiers_d_exemple_identiques():
    j = load_input(DATA / "sample_input.json")
    assert load_input(DATA / "farms.csv").farms == j.farms
    x = load_input(DATA / "sample_input.xlsx")
    assert x.farms == j.farms and x.fleet.trucks == j.fleet.trucks


def test_excel_parametres():
    buf = io.BytesIO()
    with pd.ExcelWriter(buf) as w:
        pd.DataFrame([{"id": "A", "x": 1, "y": 1, "litres": 1000, "ready_time": "05:00"}]).to_excel(
            w, sheet_name="fermes", index=False)
        pd.DataFrame([("fleet", "trucks", 7), ("hub", "close_time", "12:30")],
                     columns=["section", "champ", "valeur"]).to_excel(w, sheet_name="parametres", index=False)
    inp = load_uploaded("x.xlsx", buf.getvalue())
    assert inp.fleet.trucks == 7 and inp.hub.close_time == pytest.approx(12.5)


def test_sources_acceptees_par_le_module_melange():
    blending = pytest.importorskip("blending.schema")
    out = solve(make([(9, 12, 2000, 5.0), (-9, 12, 1500, 5.0)], trucks=2))
    for s in out.integration.blending_sources:
        blending.Source.model_validate(s)


def test_api_sample_solve_et_simulation():
    assert client.get("/health").json() == {"status": "ok"}
    assert len(client.get("/fraicheur/sample").json()["farms"]) == 20
    tiny = make([(9, 12, 1000, 5.0)]).model_dump()
    out = client.post("/fraicheur/solve", json=tiny).json()
    assert out["status"] == "optimal" and out["kpis"]["profit"] == pytest.approx(369, abs=0.01)

    r = client.post("/fraicheur/simulations", json={"mode": "simulation", "input": tiny, "disruptions": [],
                                                    "noise": 0}).json()
    sid = r["session_id"]
    assert r["state"]["awaiting_user"]
    assert client.post(f"/fraicheur/simulations/{sid}/step", json={"action": "T1>F9"}).status_code == 400
    assert client.post(f"/fraicheur/simulations/{sid}/step", json={"action": "T1>F1"}).status_code == 200
    topo = client.get(f"/fraicheur/simulations/{sid}/topology").json()
    assert {n["id"] for n in topo["nodes"]} == {"HUB", "F1"}
    assert client.delete(f"/fraicheur/simulations/{sid}").status_code == 200
    assert client.get(f"/fraicheur/simulations/{sid}").status_code == 404


def test_api_upload_erreur_lisible():
    r = client.post("/fraicheur/upload", files={"file": ("f.csv", b"id,x\nA,1\n", "text/csv")})
    assert r.status_code == 422
    assert "Colonnes manquantes" in r.json()["detail"]["message"]
