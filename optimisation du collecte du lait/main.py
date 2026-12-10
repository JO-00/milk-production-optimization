"""
main.py : l'API FastAPI autour du solveur.

Lancer :  uvicorn main:app --reload
Docs   :  http://127.0.0.1:8000/docs
"""
from typing import List, Optional

import gurobipy as gp
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field, model_validator

from solveur import ProblemeInfaisable, distances_euclidiennes, resoudre_tournees

app = FastAPI(
    title="Tournées de collecte de lait",
    description="Optimisation des tournées des camions entre les fermes et l'usine (CVRP, Gurobi).",
    version="1.0",
)


# ====================== Modèles Pydantic (format des données) ======================

class Point(BaseModel):
    x: float
    y: float


class Ferme(BaseModel):
    id: int = Field(..., ge=1, description="Numéro de la ferme (>= 1, 0 est réservé à l'usine)")
    quantite: float = Field(..., gt=0, description="Litres de lait à collecter")
    x: Optional[float] = Field(None, description="Coordonnée x (si pas de matrice de distances)")
    y: Optional[float] = Field(None, description="Coordonnée y (si pas de matrice de distances)")


class Arc(BaseModel):
    de: int
    vers: int
    distance: float = Field(..., ge=0)


class Requete(BaseModel):
    fermes: List[Ferme] = Field(..., min_length=1)
    Q: float = Field(..., gt=0, description="Capacité d'un camion (litres)")
    K: int = Field(..., ge=1, description="Nombre de camions disponibles")
    usine: Point = Field(Point(x=0, y=0), description="Position de l'usine (noeud 0)")
    distances: Optional[List[Arc]] = Field(
        None, description="Distances réelles (optionnel). Sinon : distances euclidiennes.")
    limite_temps: float = Field(60, gt=0, le=600, description="Temps max de calcul (s)")

    @model_validator(mode="after")
    def verifier(self):
        ids = [f.id for f in self.fermes]
        if len(ids) != len(set(ids)):
            raise ValueError("Deux fermes ont le même id.")
        if self.distances is None:
            sans_coord = [f.id for f in self.fermes if f.x is None or f.y is None]
            if sans_coord:
                raise ValueError(f"Fermes sans coordonnées : {sans_coord}. "
                                 "Donnez x et y, ou bien la liste 'distances'.")
        return self

    model_config = {
        "json_schema_extra": {
            "example": {
                "Q": 10000, "K": 3, "usine": {"x": 0, "y": 0},
                "fermes": [
                    {"id": 1, "quantite": 3000, "x": 4, "y": 8},
                    {"id": 2, "quantite": 2500, "x": -6, "y": 5},
                    {"id": 3, "quantite": 4000, "x": 9, "y": -2},
                    {"id": 4, "quantite": 3500, "x": -3, "y": -7},
                    {"id": 5, "quantite": 2000, "x": 7, "y": 6},
                    {"id": 6, "quantite": 3000, "x": -8, "y": -3},
                    {"id": 7, "quantite": 4500, "x": 2, "y": -9},
                    {"id": 8, "quantite": 1500, "x": -1, "y": 10},
                ],
            }
        }
    }


class Tournee(BaseModel):
    camion: int
    trajet: List[int]
    charge: float
    distance: float


class Reponse(BaseModel):
    Z: float = Field(..., description="Distance totale minimale")
    optimal: bool = Field(..., description="False si Gurobi s'est arrêté à la limite de temps")
    nb_camions_utilises: int
    tournees: List[Tournee]
    temps_calcul_s: float


# ====================== Routes ======================

@app.get("/")
def accueil():
    return {"message": "API des tournées de collecte. Documentation : /docs"}


@app.post("/resoudre", response_model=Reponse)
def resoudre(req: Requete):
    q = {f.id: f.quantite for f in req.fermes}

    # 1) Construire la matrice des distances c[i, j]
    if req.distances is None:
        coord = {0: (req.usine.x, req.usine.y)}
        coord.update({f.id: (f.x, f.y) for f in req.fermes})
        c = distances_euclidiennes(coord)
    else:
        c = {(a.de, a.vers): a.distance for a in req.distances}
        noeuds = [0] + list(q)
        manquants = [(i, j) for i in noeuds for j in noeuds if i != j and (i, j) not in c]
        if manquants:
            raise HTTPException(422, f"Distances manquantes pour les arcs : {manquants[:10]}")

    # 2) Appeler le solveur
    try:
        res = resoudre_tournees(q, req.Q, req.K, c, req.limite_temps)
    except ProblemeInfaisable as e:
        raise HTTPException(status_code=422, detail=f"Problème infaisable : {e}")
    except gp.GurobiError as e:
        # ex. : licence pip limitée (trop de variables / contraintes)
        if e.errno == 10010:
            raise HTTPException(status_code=413, detail=(
                "Modèle trop grand pour la licence gratuite de Gurobi (pip). "
                "Réduisez le nombre de fermes ou installez la licence académique."))
        raise HTTPException(status_code=500, detail=f"Erreur Gurobi {e.errno} : {e.message}")

    # 3) Mettre en forme la réponse
    tournees = []
    for n, t in enumerate(res["tournees"], 1):
        tournees.append(Tournee(
            camion=n,
            trajet=t,
            charge=sum(q[f] for f in t if f != 0),
            distance=round(sum(c[t[k], t[k + 1]] for k in range(len(t) - 1)), 1),
        ))

    return Reponse(
        Z=round(res["Z"], 1),
        optimal=res["optimal"],
        nb_camions_utilises=len(tournees),
        tournees=tournees,
        temps_calcul_s=res["temps_calcul_s"],
    )
