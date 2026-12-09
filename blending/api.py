"""
api.py : interface HTTP du module Mélange (FastAPI).

Ce fichier est une couche mince : toute la logique est dans loader / solver /
scenarios. Il sert un frontend séparé (React, HTML/JS, ...). Une page Streamlit
n'en a pas besoin : elle appelle directement les fonctions Python.

Routes (préfixe /blending) :
    GET  /blending/sample      exemple d'entrée (pour démarrer sans fichier)
    POST /blending/upload      fichiers CSV / Excel / JSON  ->  BlendingInput
    POST /blending/solve       BlendingInput                ->  BlendingOutput
    POST /blending/scenarios   BlendingInput (+ scénarios)  ->  ScenarioComparison

Lancer seul (documentation interactive sur http://127.0.0.1:8000/docs) :
    uvicorn modules.blending.api:app --reload

Intégrer dans l'application commune du groupe :
    from modules.blending.api import router as blending_router
    app.include_router(blending_router)

Dépendances : fastapi, uvicorn, python-multipart
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict

try:  # exécution comme package (modules.blending.api)
    from .loader import DataLoadError, load_json, load_uploaded
    from .scenarios import (
        Scenario,
        ScenarioComparison,
        ScenarioError,
        compare,
        default_scenarios,
    )
    from .schema import BlendingInput, BlendingOutput
    from .solver import solve
except ImportError:  # exécution à plat (dossier simple)
    from loader import DataLoadError, load_json, load_uploaded
    from scenarios import Scenario, ScenarioComparison, ScenarioError, compare, default_scenarios
    from schema import BlendingInput, BlendingOutput
    from solver import solve

SAMPLE_PATH = Path(__file__).resolve().parent / "data" / "sample_input.json"

router = APIRouter(prefix="/blending", tags=["blending"])


class ScenariosRequest(BaseModel):
    """Corps de POST /blending/scenarios."""

    model_config = ConfigDict(extra="forbid")

    input: BlendingInput
    # None ou absent : on utilise les 4 scénarios types (default_scenarios)
    scenarios: Optional[list[Scenario]] = None


def _unprocessable(err: Exception, problems: list[str] | None = None) -> HTTPException:
    """Erreur 422 avec la liste des problèmes, lisible par la page."""
    return HTTPException(
        status_code=422,
        detail={"message": str(err), "problems": problems or str(err).split("\n")},
    )


@router.get("/sample", response_model=BlendingInput)
def get_sample() -> BlendingInput:
    """Entrée d'exemple, pour tester la page sans fichier."""
    try:
        return load_json(SAMPLE_PATH)
    except DataLoadError as err:  # fichier d'exemple absent ou invalide
        raise HTTPException(status_code=404, detail=str(err)) from err


@router.post("/upload", response_model=BlendingInput)
async def upload(
    files: list[UploadFile] = File(..., description="1 .json, 1 .xlsx ou 2 .csv (sources puis products)"),
    shortage_penalty: Optional[float] = None,
) -> BlendingInput:
    """Convertit des fichiers téléversés en `BlendingInput` validé.

    - un fichier .json
    - un fichier .xlsx (feuilles sources, products, params)
    - deux fichiers .csv : le nom contient « source » pour les sources et
      « product » ou « produit » pour les produits (sinon : 1er = sources).
    """
    contents = {f.filename or f"fichier{i}": await f.read() for i, f in enumerate(files)}
    try:
        return load_uploaded(contents, shortage_penalty)
    except DataLoadError as err:
        raise _unprocessable(err, err.problems) from err


@router.post("/solve", response_model=BlendingOutput)
def post_solve(inp: BlendingInput) -> BlendingOutput:
    """Résout le problème de mélange.

    Les données invalides sont refusées automatiquement (422) grâce au
    schéma pydantic. Fonction synchrone : FastAPI l'exécute dans un thread,
    ce qui ne bloque pas le serveur pendant la résolution.
    """
    return solve(inp)


@router.post("/scenarios", response_model=ScenarioComparison)
def post_scenarios(request: ScenariosRequest) -> ScenarioComparison:
    """Compare la situation de base à des scénarios."""
    scenarios = request.scenarios
    if scenarios is None:
        scenarios = default_scenarios(request.input)
    try:
        return compare(request.input, scenarios)
    except ScenarioError as err:
        raise _unprocessable(err) from err


# Application autonome (pour tester le module seul ; le groupe peut plutôt
# inclure `router` dans son application commune).
app = FastAPI(title="Module Mélange (PL)", version="1.0")
app.add_middleware(
    CORSMiddleware,
    # serveurs de développement usuels de React / Vite
    allow_origins=["http://localhost:3000", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
