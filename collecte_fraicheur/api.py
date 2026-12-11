"""Routes FastAPI du module Collecte fraîcheur.

Lancer seul (depuis la racine du dépôt) :
    uvicorn collecte_fraicheur.api:app --reload --port 8006
Puis ouvrir http://127.0.0.1:8006/docs
"""
from __future__ import annotations

from typing import Literal, Optional
from uuid import uuid4

from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field

from .config import load_settings
from .engine import DayEngine, Disruption, compare_policies, default_disruptions
from .loader import DataLoadError, load_uploaded, sample_input
from .scenarios import PRESETS, Scenario, compare
from .schema import CollectionInput, CollectionOutput
from .solver import solve

router = APIRouter(prefix="/fraicheur", tags=["collecte fraîcheur"])
SESSIONS: dict[str, DayEngine] = {}
MAX_SESSIONS = 50


def _bad_data(err: DataLoadError) -> HTTPException:
    return HTTPException(status_code=422, detail={"message": str(err), "problems": err.problems})


# ---------- données ----------
@router.get("/sample", response_model=CollectionInput)
def get_sample():
    """Exemple d'entrée (20 fermes, 4 camions) à copier dans /fraicheur/solve."""
    return sample_input()


@router.get("/config")
def get_config():
    """Seuils de fraîcheur utilisés (et d'où ils viennent), conversion litres -> jetons."""
    return load_settings()


@router.post("/upload", response_model=CollectionInput)
async def post_upload(file: UploadFile = File(...)):
    """Fichier CSV (fermes), Excel (feuilles fermes + parametres) ou JSON (entrée complète)."""
    try:
        return load_uploaded(file.filename, await file.read())
    except DataLoadError as e:
        raise _bad_data(e)


# ---------- plan optimal ----------
@router.post("/solve", response_model=CollectionOutput)
def post_solve(inp: CollectionInput):
    """Plan optimal de la journée : tournées, classes de fraîcheur, indicateurs, sorties vers les autres modules."""
    return solve(inp)


class ScenarioRequest(BaseModel):
    base: Optional[CollectionInput] = None          # None = données d'exemple
    scenarios: Optional[list[Scenario]] = None      # None = scénarios prédéfinis
    time_limit: float = Field(5.0, gt=0, le=60, description="Limite de calcul par scénario (s)")


@router.get("/scenarios/presets", response_model=list[Scenario])
def get_presets():
    return PRESETS


@router.post("/scenarios")
def post_scenarios(req: ScenarioRequest):
    """Compare le cas de base avec chaque scénario (profit, litres, fraîcheur, km...)."""
    return compare(req.base or sample_input(), req.scenarios, req.time_limit)


# ---------- journée simulée ----------
class CreateSimRequest(BaseModel):
    mode: Literal["simplex", "simulation", "hybrid"] = "simplex"
    policy: Literal["reoptimisation", "plan_fixe"] = "reoptimisation"
    input: Optional[CollectionInput] = None
    disruptions: Optional[list[Disruption]] = Field(
        None, description="None = perturbations d'exemple ; [] = journée sans imprévu")
    noise: float = Field(0.10, ge=0, le=0.5, description="Bruit sur les temps de trajet (écart-type relatif)")
    seed: int = 7
    replan_threshold_min: float = Field(10, ge=0, description="Écart (min) qui déclenche une ré-optimisation")


class StepRequest(BaseModel):
    action: Optional[str] = Field(None, description="'T2>F05', 'T2>HUB', 'WAIT' ou 'SIMPLEX' (hybride)")


class CompareRequest(BaseModel):
    input: Optional[CollectionInput] = None
    disruptions: Optional[list[Disruption]] = None
    noise: float = Field(0.10, ge=0, le=0.5)
    seed: int = 7


def _engine(session_id: str) -> DayEngine:
    eng = SESSIONS.get(session_id)
    if eng is None:
        raise HTTPException(status_code=404, detail="Session de simulation introuvable.")
    return eng


@router.get("/disruptions/sample", response_model=list[Disruption])
def get_sample_disruptions():
    return default_disruptions(sample_input())


@router.post("/simulations")
def create_simulation(req: CreateSimRequest):
    inp = req.input or sample_input()
    dis = default_disruptions(inp) if req.disruptions is None else req.disruptions
    eng = DayEngine(inp, mode=req.mode, policy=req.policy, disruptions=dis, noise=req.noise, seed=req.seed,
                    replan_threshold_min=req.replan_threshold_min)
    events = eng.advance()
    if len(SESSIONS) >= MAX_SESSIONS:
        SESSIONS.pop(next(iter(SESSIONS)))
    sid = str(uuid4())
    SESSIONS[sid] = eng
    return {"session_id": sid, "events": events, "state": eng.get_snapshot()}


@router.get("/simulations/{session_id}")
def get_simulation(session_id: str):
    return {"session_id": session_id, "state": _engine(session_id).get_snapshot()}


@router.post("/simulations/{session_id}/step")
def step_simulation(session_id: str, req: StepRequest):
    eng = _engine(session_id)
    try:
        events = eng.submit_action(req.action)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"session_id": session_id, "events": events, "state": eng.get_snapshot()}


@router.get("/simulations/{session_id}/topology")
def get_topology(session_id: str):
    """Hub, fermes (positions) et routes du graphe, pour dessiner la carte."""
    return _engine(session_id).topology()


@router.delete("/simulations/{session_id}")
def delete_simulation(session_id: str):
    _engine(session_id)
    del SESSIONS[session_id]
    return {"status": "deleted", "session_id": session_id}


@router.post("/simulations/compare")
def post_compare(req: CompareRequest):
    """Même journée perturbée, trois pilotages : approche classique, plan fixe, ré-optimisation."""
    inp = req.input or sample_input()
    dis = default_disruptions(inp) if req.disruptions is None else req.disruptions
    return compare_policies(inp, dis, req.noise, req.seed)


app = FastAPI(title="Module Collecte fraîcheur — Micro-hub laitier",
              description="Tournées de collecte qui valorisent la fraîcheur du lait (PLM, Gurobi) "
                          "et journée simulée avec ré-optimisation à horizon glissant.")
app.include_router(router)


@app.get("/health")
def health():
    return {"status": "ok"}
