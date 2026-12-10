"""Routes FastAPI du module Énergie.

Lancer seul (depuis la racine du dépôt) :
    uvicorn energy.api:app --reload --port 8005
Puis ouvrir http://127.0.0.1:8005/docs
"""
import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, FastAPI
from pydantic import BaseModel

from .scenarios import PRESETS, Scenario, compare
from .schema import EnergyInput, EnergyOutput
from .solver import solve

SAMPLE_PATH = Path(__file__).parent / "data" / "sample_input.json"

router = APIRouter(prefix="/energy", tags=["energy"])


def _sample() -> EnergyInput:
    return EnergyInput.model_validate(json.loads(SAMPLE_PATH.read_text(encoding="utf-8")))


@router.get("/sample", response_model=EnergyInput)
def get_sample():
    """Exemple d'entrée (24 h) à copier dans /energy/solve."""
    return _sample()


@router.post("/solve", response_model=EnergyOutput)
def post_solve(inp: EnergyInput):
    """Résout le planning énergétique optimal pour les heures données."""
    return solve(inp)


class ScenarioRequest(BaseModel):
    base: Optional[EnergyInput] = None        # None = données d'exemple
    scenarios: Optional[list[Scenario]] = None  # None = scénarios prédéfinis


@router.get("/scenarios/presets", response_model=list[Scenario])
def get_presets():
    return PRESETS


@router.post("/scenarios")
def post_scenarios(req: ScenarioRequest):
    """Compare le cas de base avec chaque scénario (coût, réseau, manque…)."""
    return compare(req.base or _sample(), req.scenarios)


app = FastAPI(title="Module Énergie — Micro-hub laitier",
              description="Planification énergétique (solaire + réseau + batterie) par programmation linéaire.")
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "ok"}
