"""Résolution du modèle, lecture des résultats et des prix duaux.

Exemple en ligne de commande (depuis la racine du dépôt) :
    python -m energy.solver energy/data/sample_input.json
"""
import json
import sys

import gurobipy as gp
from gurobipy import GRB

from .model import build_model
from .schema import EnergyInput, EnergyOutput, HourResult, Kpis, ShadowPrices


def _r(x: float, nd: int = 3) -> float:
    v = round(x, nd)
    return 0.0 if v == 0 else v  # évite les "-0.0"


def solve(inp: EnergyInput) -> EnergyOutput:
    try:
        m, v, cons = build_model(inp)
        m.optimize()
    except gp.GurobiError as e:
        return EnergyOutput(status="error", message=f"Erreur Gurobi : {e}")

    if m.Status == GRB.INFEASIBLE:
        return EnergyOutput(status="infeasible", message="Modèle infaisable (vérifier les données batterie).")
    if m.Status != GRB.OPTIMAL:
        return EnergyOutput(status="error", message=f"Statut Gurobi inattendu : {m.Status}")

    H = inp.hours
    T = range(len(H))
    M = inp.params.shortage_penalty

    schedule = []
    for t in T:
        su = v["solar_used"][t].X
        schedule.append(HourResult(
            hour=H[t].hour,
            demand=_r(H[t].demand_kwh),
            solar_available=_r(H[t].solar_kwh),
            solar_used=_r(su),
            solar_curtailed=_r(H[t].solar_kwh - su),
            grid=_r(v["grid"][t].X),
            charge=_r(v["charge"][t].X),
            discharge=_r(v["discharge"][t].X),
            battery_level=_r(v["battery"][t].X),
            shortage=_r(v["shortage"][t].X),
            # Pi d'une contrainte d'égalité "besoin" = coût d'un kWh de besoin en plus à l'heure t
            marginal_cost=_r(cons["demand"][t].Pi, 4),
        ))

    grid_cost = sum(H[t].grid_price * v["grid"][t].X for t in T)
    shortage_kwh = sum(v["shortage"][t].X for t in T)
    total_demand = sum(h.demand_kwh for h in H)
    total_grid = sum(v["grid"][t].X for t in T)
    solar_used = sum(v["solar_used"][t].X for t in T)

    # Prix duaux des ressources. Pour une contrainte "≤" dans un problème de
    # minimisation, Pi ≤ 0 : −Pi = économie si on augmente le second membre de 1.
    # La capacité B apparaît dans toutes les contraintes b_t ≤ B, donc
    # dCoût/dB = Σ_t Pi_t (idem pour Cmax et Gmax).
    cap_value = -sum(cons["capacity"][t].Pi for t in T)
    rate_value = -sum(cons["rate_charge"][t].Pi + cons["rate_discharge"][t].Pi for t in T)
    grid_value = (-sum(cons["grid"][t].Pi for t in T)) if "grid" in cons else None

    return EnergyOutput(
        status="optimal",
        total_cost=_r(grid_cost + M * shortage_kwh, 2),
        grid_cost=_r(grid_cost, 2),
        shortage_cost=_r(M * shortage_kwh, 2),
        schedule=schedule,
        kpis=Kpis(
            total_demand_kwh=_r(total_demand, 1),
            total_grid_kwh=_r(total_grid, 1),
            total_solar_used_kwh=_r(solar_used, 1),
            solar_share=_r(1 - (total_grid + shortage_kwh) / total_demand, 3) if total_demand else 0.0,
            peak_grid_kwh=_r(max(v["grid"][t].X for t in T), 1),
            total_shortage_kwh=_r(shortage_kwh, 1),
        ),
        shadow_prices=ShadowPrices(
            battery_capacity=_r(cap_value, 4),
            battery_rate=_r(rate_value, 4),
            grid_limit=None if grid_value is None else _r(grid_value, 4),
        ),
    )


def print_result(out: EnergyOutput) -> None:
    print(f"Statut : {out.status}  {out.message}")
    if out.status != "optimal":
        return
    print(f"Coût total : {out.total_cost} DT  (réseau {out.grid_cost} DT, pénalité manque {out.shortage_cost} DT)\n")
    print(f"{'h':>3} {'besoin':>7} {'solaire':>8} {'réseau':>7} {'charge':>7} {'décharge':>8} {'batterie':>8} {'manque':>7} {'coût marg.':>10}")
    for r in out.schedule:
        print(f"{r.hour:>3} {r.demand:>7.1f} {r.solar_used:>8.1f} {r.grid:>7.1f} {r.charge:>7.1f} "
              f"{r.discharge:>8.1f} {r.battery_level:>8.1f} {r.shortage:>7.1f} {r.marginal_cost:>10.3f}")
    k, s = out.kpis, out.shadow_prices
    print(f"\nPart couverte sans réseau : {k.solar_share:.1%}   pic réseau : {k.peak_grid_kwh} kWh")
    print(f"Valeur de +1 kWh de batterie : {s.battery_capacity} DT/jour")
    print(f"Valeur de +1 kWh/h de vitesse : {s.battery_rate} DT/jour")
    if s.grid_limit is not None:
        print(f"Valeur de +1 kWh/h de contrat réseau : {s.grid_limit} DT/jour")


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "energy/data/sample_input.json"
    with open(path, encoding="utf-8") as f:
        data = EnergyInput.model_validate(json.load(f))
    print_result(solve(data))
