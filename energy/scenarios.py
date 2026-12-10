"""Scénarios : on modifie l'entrée, on relance le solveur, on compare au cas de base.

Exemple :
    python -m energy.scenarios energy/data/sample_input.json
"""
import json
import sys
from typing import Optional

from pydantic import BaseModel, Field

from .schema import EnergyInput, EnergyOutput
from .solver import solve


class Scenario(BaseModel):
    name: str
    description: str = ""
    solar_factor: float = Field(1.0, ge=0, description="Multiplie la production solaire")
    demand_factor: float = Field(1.0, ge=0, description="Multiplie le besoin de l'usine")
    price_factor: float = Field(1.0, ge=0, description="Multiplie le prix du réseau...")
    price_hours: Optional[list[int]] = Field(None, description="...seulement à ces heures (None = toutes)")
    battery_capacity_factor: float = Field(1.0, ge=0, description="Multiplie la capacité batterie")
    grid_max_kwh: Optional[float] = Field(None, ge=0, description="Nouvelle limite réseau (None = inchangée)")


PRESETS: list[Scenario] = [
    Scenario(name="nuageux", description="Journée nuageuse : solaire −60 %", solar_factor=0.4),
    Scenario(name="sans_batterie", description="Pas de batterie", battery_capacity_factor=0.0),
    Scenario(name="grande_batterie", description="Batterie deux fois plus grande", battery_capacity_factor=2.0),
    Scenario(name="pointe_x2", description="Prix de pointe (17h–21h) doublé",
             price_factor=2.0, price_hours=[17, 18, 19, 20]),
    Scenario(name="hausse_demande", description="Besoin de l'usine +30 %", demand_factor=1.3),
    Scenario(name="contrat_reduit", description="Contrat réseau limité à 30 kWh/h", grid_max_kwh=30),
]


def apply_scenario(base: EnergyInput, sc: Scenario) -> EnergyInput:
    data = base.model_copy(deep=True)
    for h in data.hours:
        h.solar_kwh *= sc.solar_factor
        h.demand_kwh *= sc.demand_factor
        if sc.price_hours is None or h.hour in sc.price_hours:
            h.grid_price *= sc.price_factor
    bat = data.battery
    bat.capacity_kwh *= sc.battery_capacity_factor
    bat.initial_kwh = min(bat.initial_kwh, bat.capacity_kwh)
    if sc.grid_max_kwh is not None:
        data.params.grid_max_kwh = sc.grid_max_kwh
    return data


def _summary(name: str, description: str, out: EnergyOutput, base: Optional[EnergyOutput]) -> dict:
    if out.status != "optimal":
        return {"name": name, "description": description, "status": out.status}
    s = {
        "name": name,
        "description": description,
        "status": out.status,
        "total_cost": out.total_cost,
        "grid_kwh": out.kpis.total_grid_kwh,
        "solar_share": out.kpis.solar_share,
        "shortage_kwh": out.kpis.total_shortage_kwh,
        "battery_capacity_value": out.shadow_prices.battery_capacity,
    }
    if base is not None and base.status == "optimal":
        s["delta_cost"] = round(out.total_cost - base.total_cost, 2)
        s["delta_cost_pct"] = round(100 * (out.total_cost - base.total_cost) / base.total_cost, 1) \
            if base.total_cost else None
    return s


def compare(base: EnergyInput, scenarios: Optional[list[Scenario]] = None) -> dict:
    scenarios = PRESETS if scenarios is None else scenarios
    base_out = solve(base)
    results = [_summary("base", "Cas de base", base_out, None)]
    for sc in scenarios:
        results.append(_summary(sc.name, sc.description, solve(apply_scenario(base, sc)), base_out))
    return {"base": base_out.model_dump(), "comparison": results}


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "energy/data/sample_input.json"
    with open(path, encoding="utf-8") as f:
        base = EnergyInput.model_validate(json.load(f))
    res = compare(base)
    print(f"{'scénario':<16} {'coût (DT)':>9} {'Δ coût':>8} {'réseau kWh':>11} {'sans réseau':>11} {'manque':>7}")
    for r in res["comparison"]:
        if r["status"] != "optimal":
            print(f"{r['name']:<16} {r['status']}")
            continue
        delta = "" if "delta_cost" not in r else f"{r['delta_cost']:+.2f}"
        print(f"{r['name']:<16} {r['total_cost']:>9.2f} {delta:>8} {r['grid_kwh']:>11.1f} "
              f"{r['solar_share']:>10.1%} {r['shortage_kwh']:>7.1f}")
