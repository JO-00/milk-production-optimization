"""
solver.py : résout le modèle de mélange et renvoie un `BlendingOutput`.

Utilisation en Python :
    from modules.blending.solver import solve
    output = solve(blending_input)

Utilisation en ligne de commande :
    python -m modules.blending.solver data/sample_input.json
"""

from __future__ import annotations

import sys
from pathlib import Path

import gurobipy as gp
from gurobipy import GRB

try:  # exécution comme package (modules.blending.solver)
    from .model import build_model
    from .schema import (
        AllocationLine,
        BlendingInput,
        BlendingOutput,
        ProductQuality,
    )
except ImportError:  # exécution à plat (dossier simple)
    from model import build_model
    from schema import (
        AllocationLine,
        BlendingInput,
        BlendingOutput,
        ProductQuality,
    )

# Les valeurs plus petites que ce seuil sont du bruit numérique du solveur.
EPS = 1e-6


def _clean(value: float) -> float:
    """Supprime le bruit numérique (1e-12 devient 0.0) et arrondit."""
    return 0.0 if abs(value) < EPS else round(value, 6)


def solve(inp: BlendingInput, verbose: bool = False) -> BlendingOutput:
    """Résout le problème de mélange.

    Le modèle reste réalisable même en cas de pénurie (variable d'écart),
    donc le statut attendu est 'optimal'. Les autres statuts ne devraient
    apparaître qu'en cas de problème technique (licence, mémoire, ...).
    """
    try:
        bm = build_model(inp)
        model = bm.model
        model.Params.OutputFlag = 1 if verbose else 0
        # Statuts définitifs : évite le statut ambigu INF_OR_UNBD
        model.Params.DualReductions = 0
        model.optimize()
    except gp.GurobiError as err:
        return BlendingOutput(status="error", message=f"Erreur Gurobi : {err}")

    if model.Status == GRB.INFEASIBLE:
        return BlendingOutput(
            status="infeasible", message="Le modèle n'a aucune solution réalisable."
        )
    if model.Status == GRB.UNBOUNDED:
        return BlendingOutput(status="unbounded", message="Le modèle est non borné.")
    if model.Status != GRB.OPTIMAL:
        return BlendingOutput(
            status="error", message=f"Statut Gurobi inattendu : {model.Status}"
        )

    sources = {s.id: s for s in inp.sources}

    # --- Allocation (x_ij) ----------------------------------------------
    allocation = []
    for (i, j), var in bm.x.items():
        liters = _clean(var.X)
        if liters > 0:
            allocation.append(AllocationLine(source=i, product=j, liters=liters))

    # --- Qualité du mélange obtenu (moyennes pondérées par le volume) ----
    quality: dict[str, ProductQuality] = {}
    for prod in inp.products:
        lines = [a for a in allocation if a.product == prod.id]
        total = sum(a.liters for a in lines)
        if total > 0:
            fat = sum(sources[a.source].fat * a.liters for a in lines) / total
            protein = sum(sources[a.source].protein * a.liters for a in lines) / total
            quality[prod.id] = ProductQuality(fat=round(fat, 4), protein=round(protein, 4))
        else:
            quality[prod.id] = ProductQuality()  # aucun litre : pas de moyenne

    # --- Coût d'achat (sans pénalité) ------------------------------------
    purchase_cost = sum(sources[a.source].cost * a.liters for a in allocation)

    return BlendingOutput(
        status="optimal",
        total_cost=round(purchase_cost, 4),
        objective_value=round(model.ObjVal, 4),
        allocation=allocation,
        blend_quality=quality,
        shortage={j: _clean(var.X) for j, var in bm.s.items()},
        # Pi : variation de l'objectif pour 1 litre de disponibilité en plus
        # (négatif = économie).
        shadow_prices={i: _clean(c.Pi) for i, c in bm.availability.items()},
    )


def main(argv: list[str] | None = None) -> int:
    """Interface en ligne de commande : lit un JSON, affiche le résultat."""
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("Usage : python -m modules.blending.solver <fichier_entree.json>")
        return 2

    inp = BlendingInput.model_validate_json(Path(args[0]).read_text(encoding="utf-8"))
    output = solve(inp)
    print(output.model_dump_json(indent=2))
    return 0 if output.is_optimal else 1


if __name__ == "__main__":
    raise SystemExit(main())