"""Scénarios : on modifie l'entrée, on relance le solveur, on compare au cas de base.

Exemple :
    python -m collecte_fraicheur.scenarios collecte_fraicheur/data/sample_input.json
"""
from __future__ import annotations

import json
import sys
from typing import Literal, Optional

from pydantic import BaseModel, Field

from .schema import CollectionInput, CollectionOutput
from .solver import hint_from, solve


class Scenario(BaseModel):
    name: str
    description: str = ""
    trucks_delta: int = Field(0, description="Camions en plus (+) ou en moins (−)")
    capacity_factor: float = Field(1.0, gt=0, description="Multiplie la capacité des citernes")
    speed_factor: float = Field(1.0, gt=0, description="Multiplie la vitesse (0.75 = routes plus lentes)")
    fuel_price_factor: float = Field(1.0, ge=0, description="Multiplie le prix du gasoil")
    milk_price_factor: float = Field(1.0, ge=0, description="Multiplie la valeur du lait (toutes classes)")
    p1_price_factor: float = Field(1.0, ge=0, description="Multiplie la valeur du lait P1 seulement")
    penalty_factor: float = Field(1.0, ge=0, description="Multiplie la pénalité du lait laissé")
    litres_factor: float = Field(1.0, gt=0, description="Multiplie le lait de chaque ferme")
    ready_shift_h: float = Field(0.0, description="Décale toutes les fins de traite (h)")
    close_time: Optional[float] = Field(None, description="Nouvelle heure de fermeture de la réception")
    closed_farms: list[str] = Field(default_factory=list, description="Fermes sans collecte ce jour-là")
    objective: Optional[Literal["profit", "distance"]] = None


PRESETS: list[Scenario] = [
    Scenario(name="approche_distance", objective="distance",
             description="Approche classique : collecter le plus possible au moindre kilométrage, sans valoriser la fraîcheur"),
    Scenario(name="panne_camion", description="Un camion de moins (panne le matin)", trucks_delta=-1),
    Scenario(name="gasoil_cher", description="Prix du gasoil +50 %", fuel_price_factor=1.5),
    Scenario(name="routes_lentes", description="Pluie ou travaux : vitesse −25 %", speed_factor=0.75),
    Scenario(name="traite_tardive", description="Toutes les traites finissent 1 h plus tard", ready_shift_h=1.0),
    Scenario(name="prime_fraicheur", description="Lait P1 payé 20 % plus cher", p1_price_factor=1.2),
    Scenario(name="pic_production", description="Pic de printemps : +25 % de lait dans chaque ferme", litres_factor=1.25),
    Scenario(name="fermeture_12h", description="Réception fermée à 12:00 au lieu de 14:00", close_time=12.0),
]


def apply_scenario(base: CollectionInput, sc: Scenario) -> CollectionInput:
    d = base.model_copy(deep=True)
    d.fleet.trucks = max(0, d.fleet.trucks + sc.trucks_delta)
    d.fleet.capacity_l *= sc.capacity_factor
    d.fleet.speed_kmh *= sc.speed_factor
    d.fleet.fuel_price *= sc.fuel_price_factor
    for c in ("P1", "P2", "P3"):
        setattr(d.prices, c, getattr(d.prices, c) * sc.milk_price_factor)
    d.prices.P1 *= sc.p1_price_factor
    d.prices.uncollected_penalty *= sc.penalty_factor
    d.farms = [f for f in d.farms if f.id not in set(sc.closed_farms)]
    for f in d.farms:
        f.litres *= sc.litres_factor
        f.ready_time = min(24.0, f.ready_time + sc.ready_shift_h)
        if f.latest_pickup is not None:
            f.latest_pickup = min(24.0, f.latest_pickup + sc.ready_shift_h)
    if sc.close_time is not None:
        d.hub.close_time = sc.close_time
    if sc.objective is not None:
        d.solver.objective = sc.objective
    return CollectionInput.model_validate(d.model_dump())    # re-valide (fenêtres, ids...)


def _summary(name: str, description: str, out: CollectionOutput, base: Optional[CollectionOutput]) -> dict:
    if out.kpis is None:
        return {"name": name, "description": description, "status": out.status, "message": out.message}
    k = out.kpis
    s = {
        "name": name, "description": description, "status": out.status,
        "profit": k.profit, "litres_collected": k.litres_collected, "litres_left": k.litres_left,
        "litres_by_class": k.litres_by_class, "fresh_share": k.fresh_share, "avg_age_h": k.avg_age_h,
        "km": k.total_km, "trucks_used": k.trucks_used, "transport_cost_per_litre": k.transport_cost_per_litre,
        "gap": out.gap,
    }
    if base is not None and base.kpis is not None:
        s["delta_profit"] = round(k.profit - base.kpis.profit, 2)
        s["delta_profit_pct"] = round(100 * (k.profit - base.kpis.profit) / abs(base.kpis.profit), 1) \
            if base.kpis.profit else None
    return s


def compare(base: CollectionInput, scenarios: Optional[list[Scenario]] = None,
            time_limit: Optional[float] = 5.0) -> dict:
    """Résout chaque scénario avec la même limite que le cas de base, en partant de ses tournées.
    Le cas de base est ensuite recalculé avec les tournées des scénarios comme points de départ :
    un écart ne peut donc pas venir d'un cas de base mal résolu."""
    scenarios = PRESETS if scenarios is None else scenarios
    base = base.model_copy(deep=True)
    if time_limit is not None:
        base.solver.time_limit = time_limit
    base_out = solve(base)
    outs = []
    for sc in scenarios:
        try:
            data = apply_scenario(base, sc)
        except ValueError as e:
            outs.append((sc, None, str(e)))
            continue
        # Pas de warm start si l'objectif change (l'approche distance ignore la fraîcheur)
        same_obj = sc.objective in (None, base.solver.objective)
        outs.append((sc, solve(data, hint_from(base_out) if same_obj else None), None))
    # Deuxième passe sur le cas de base
    candidates = [hint_from(o) for sc, o, _ in outs
                  if o is not None and o.routes and sc.objective in (None, base.solver.objective) and not sc.closed_farms]
    if base_out.routes and candidates:
        better = solve(base, hint_from(base_out), candidates)
        if better.kpis is not None and better.kpis.profit > base_out.kpis.profit:
            base_out = better
    results = [_summary("base", "Cas de base", base_out, None)]
    for sc, o, err in outs:
        if o is None:
            results.append({"name": sc.name, "description": sc.description, "status": "error", "message": err})
        else:
            results.append(_summary(sc.name, sc.description, o, base_out))
    return {"base": base_out.model_dump(), "comparison": results}


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "collecte_fraicheur/data/sample_input.json"
    with open(path, encoding="utf-8") as f:
        base = CollectionInput.model_validate(json.load(f))
    res = compare(base)
    print(f"{'scénario':<18} {'profit':>9} {'Δ profit':>9} {'collecté':>9} {'laissé':>7} {'P1':>6} {'km':>6}")
    for r in res["comparison"]:
        if "profit" not in r:
            print(f"{r['name']:<18} {r['status']} {r.get('message', '')}")
            continue
        delta = f"{r['delta_profit']:+.0f}" if "delta_profit" in r else ""
        print(f"{r['name']:<18} {r['profit']:>9.0f} {delta:>9} {r['litres_collected']:>9.0f} {r['litres_left']:>7.0f} "
              f"{r['fresh_share']:>6.0%} {r['km']:>6.0f}")
