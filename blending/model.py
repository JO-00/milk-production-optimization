"""
model.py : construction du modèle Gurobi du module Mélange (PL).

Ce fichier ne résout rien et ne lit aucun fichier : il transforme un
`BlendingInput` en un modèle gurobipy prêt à être résolu (voir solver.py).

Modèle (voir README, section 2)
-------------------------------
Ensembles   : I = sources de lait, J = produits
Variables   : x[i,j] >= 0   litres de la source i affectés au produit j
              s[j]   >= 0   litres de demande non satisfaite du produit j
Objectif    : min  sum_ij c_i * x_ij  +  M * sum_j s_j
Contraintes :
    (disponibilité)   sum_j x_ij                 <= a_i           pour tout i
    (demande)         sum_i x_ij + s_j           >= D_j           pour tout j
    (gras min)        sum_i (f_i - fmin_j) x_ij  >= 0             pour tout j
    (gras max)        sum_i (f_i - fmax_j) x_ij  <= 0             pour tout j
    (protéines min)   sum_i (p_i - pmin_j) x_ij  >= 0             pour tout j
    (fraîcheur)       x_ij n'existe que si la source i est assez fraîche
                      pour le produit j (A_ij = 1)

Les normes de teneur sont des rapports (gras total / volume total). On les
linéarise en multipliant par le volume : sum_i f_i x_ij >= fmin_j sum_i x_ij,
ce qui donne les contraintes ci-dessus.
"""

from __future__ import annotations

from dataclasses import dataclass

import gurobipy as gp
from gurobipy import GRB

try:  # exécution comme package (modules.blending.model)
    from .schema import BlendingInput
except ImportError:  # exécution à plat (dossier simple)
    from schema import BlendingInput


@dataclass
class BlendingModel:
    """Le modèle Gurobi et les objets dont le solveur a besoin pour lire
    les résultats."""

    model: gp.Model
    x: dict[tuple[str, str], gp.Var]  # (source, produit) -> litres
    s: dict[str, gp.Var]  # produit -> litres non satisfaits
    availability: dict[str, gp.Constr]  # source -> contrainte de disponibilité
    demand: dict[str, gp.Constr]  # produit -> contrainte de demande


def build_model(inp: BlendingInput, name: str = "blending") -> BlendingModel:
    """Construit le modèle Gurobi à partir de l'entrée validée."""
    m = gp.Model(name)

    sources = {src.id: src for src in inp.sources}
    penalty = inp.params.shortage_penalty

    # --- Variables -------------------------------------------------------
    # x[i,j] n'est créée que pour les couples compatibles (fraîcheur).
    x: dict[tuple[str, str], gp.Var] = {}
    for src in inp.sources:
        for prod in inp.products:
            if prod.accepts(src):
                x[src.id, prod.id] = m.addVar(
                    lb=0.0, name=f"x[{src.id},{prod.id}]"
                )

    s = {
        prod.id: m.addVar(lb=0.0, name=f"short[{prod.id}]")
        for prod in inp.products
    }

    # --- Objectif --------------------------------------------------------
    m.setObjective(
        gp.quicksum(sources[i].cost * var for (i, _j), var in x.items())
        + penalty * gp.quicksum(s.values()),
        GRB.MINIMIZE,
    )

    # --- Contraintes -----------------------------------------------------
    # Disponibilité de chaque source
    availability: dict[str, gp.Constr] = {}
    for src in inp.sources:
        used = gp.quicksum(x[src.id, p.id] for p in inp.products if (src.id, p.id) in x)
        availability[src.id] = m.addConstr(
            used <= src.available_l, name=f"avail[{src.id}]"
        )

    # Demande de chaque produit (avec la variable d'écart)
    demand: dict[str, gp.Constr] = {}
    for prod in inp.products:
        supplied = gp.quicksum(x[i, prod.id] for i in sources if (i, prod.id) in x)
        demand[prod.id] = m.addConstr(
            supplied + s[prod.id] >= prod.demand_l, name=f"demand[{prod.id}]"
        )

    # Normes de qualité (on n'ajoute une contrainte que si la norme est active)
    for prod in inp.products:
        pairs = [(i, x[i, prod.id]) for i in sources if (i, prod.id) in x]

        if prod.fat_min > 0:
            m.addConstr(
                gp.quicksum((sources[i].fat - prod.fat_min) * v for i, v in pairs) >= 0,
                name=f"fat_min[{prod.id}]",
            )
        if prod.fat_max < 100:
            m.addConstr(
                gp.quicksum((sources[i].fat - prod.fat_max) * v for i, v in pairs) <= 0,
                name=f"fat_max[{prod.id}]",
            )
        if prod.protein_min > 0:
            m.addConstr(
                gp.quicksum(
                    (sources[i].protein - prod.protein_min) * v for i, v in pairs
                )
                >= 0,
                name=f"protein_min[{prod.id}]",
            )

    m.update()
    return BlendingModel(model=m, x=x, s=s, availability=availability, demand=demand)