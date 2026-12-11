"""Comptabilité commune au plan (solver) et à la journée simulée (engine) : indicateurs,
détail par ferme et sorties vers les autres modules.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .schema import CollectionInput, FarmResult, IntegrationOutput, Kpis


@dataclass
class Delivery:
    farm: str
    litres: float
    truck: int
    pickup: float
    arrival: Optional[float]     # None : jamais arrivé au hub (fin de journée, refusé)


@dataclass
class Ledger:
    deliveries: list[Delivery] = field(default_factory=list)
    left: dict[str, float] = field(default_factory=dict)       # ferme -> litres jamais collectés
    km: float = 0.0
    driver_hours: float = 0.0
    trucks_used: set = field(default_factory=set)
    truck_cost: dict = field(default_factory=dict)             # camion -> coût de transport (DT)


def _r(v, nd=2):
    v = round(v, nd)
    return 0.0 if v == 0 else v


def summarize(inp: CollectionInput, led: Ledger):
    P, fl, fr = inp.prices, inp.fleet, inp.freshness
    by_class = {"P1": 0.0, "P2": 0.0, "P3": 0.0, "P4": 0.0}
    farm_rows: list[FarmResult] = []
    value = purchase = disposal = 0.0
    age_sum = delivered = 0.0
    truck_litres: dict[int, float] = {}
    arrivals_by_hour: dict[int, float] = {}

    classes_of: dict[str, str] = {}
    for d in led.deliveries:
        f = inp.farm(d.farm)
        price = inp.purchase(f)
        purchase += price * d.litres
        truck_litres[d.truck] = truck_litres.get(d.truck, 0.0) + d.litres
        if d.arrival is None:
            cls, age = "P4", None
        else:
            age = d.arrival - f.ready_time
            cls = fr.classify(age)
            age_sum += age * d.litres
            delivered += d.litres
            arrivals_by_hour[int(d.arrival)] = arrivals_by_hour.get(int(d.arrival), 0.0) + d.litres
        by_class[cls] += d.litres
        classes_of[d.farm] = cls
        v = P.value(cls) * d.litres
        if cls == "P4":
            disposal += P.spoiled_disposal * d.litres
        else:
            value += v
        farm_rows.append(FarmResult(
            farm=d.farm, collected=True, litres=d.litres, truck=d.truck, pickup=_r(d.pickup, 3),
            arrival_hub=None if d.arrival is None else _r(d.arrival, 3),
            age_h=None if age is None else _r(age, 2), age_class=cls,
            value=_r(v - price * d.litres)))

    left = sum(led.left.values())
    for fid, litres in led.left.items():
        farm_rows.append(FarmResult(farm=fid, collected=False, litres=litres,
                                    value=_r(-P.uncollected_penalty * litres)))
    order = {f.id: n for n, f in enumerate(inp.farms)}
    farm_rows.sort(key=lambda r: order.get(r.farm, 0))

    fuel = led.km * fl.fuel_l_per_100km / 100 * fl.fuel_price
    maint = led.km * fl.maintenance_per_km
    driver = led.driver_hours * fl.driver_per_hour
    fixed = len(led.trucks_used) * fl.fixed_cost
    penalty = P.uncollected_penalty * left
    collected = sum(d.litres for d in led.deliveries)
    transport = fuel + maint + driver + fixed
    total = collected + left

    kpis = Kpis(
        profit=_r(value - purchase - fuel - maint - driver - fixed - penalty - disposal),
        milk_value=_r(value), purchase_cost=_r(purchase), fuel_cost=_r(fuel), maintenance_cost=_r(maint),
        driver_cost=_r(driver), fixed_cost=_r(fixed), uncollected_penalty=_r(penalty), disposal_cost=_r(disposal),
        total_km=_r(led.km, 1), trucks_used=len(led.trucks_used),
        litres_total=_r(total, 0), litres_collected=_r(collected, 0),
        litres_by_class={k: _r(v, 0) for k, v in by_class.items()},
        litres_left=_r(left, 0),
        collection_rate=_r(collected / total, 3) if total else 0.0,
        fresh_share=_r(by_class["P1"] / delivered, 3) if delivered else 0.0,
        avg_age_h=_r(age_sum / delivered, 2) if delivered else None,
        transport_cost_per_litre=_r(transport / collected, 4) if collected else None,
    )

    # ---------- Sorties vers les autres modules ----------
    lpt = inp.integration.litres_per_token
    sources = []
    for d in led.deliveries:
        cls = classes_of[d.farm]
        if cls == "P4":
            continue
        f = inp.farm(d.farm)
        share = led.truck_cost.get(d.truck, 0.0) / truck_litres[d.truck] if truck_litres.get(d.truck) else 0.0
        sources.append({"id": f"{d.farm}_{cls}", "available_l": round(d.litres, 1),
                        "cost": round(inp.purchase(f) + share, 3),
                        "fat": f.fat, "protein": f.protein, "age_class": cls})
    tokens = {c: int(round(by_class[c] / lpt)) for c in ("P1", "P2", "P3")}
    lost = left + by_class["P4"]
    integration = IntegrationOutput(
        litres_per_token=lpt,
        blending_sources=sources,
        production={"tokens_by_class": tokens, "initial_milk": tokens["P1"],
                    "note": "L'API production place initial_milk en P1 ; P2/P3 sont fournis pour une future extension."},
        pollution={"wasted_milk": int(round(lost / lpt)), "litres": _r(lost, 0)},
        energy={"cooling_kwh_by_hour": [
            {"hour": h, "kwh": round(l * inp.integration.cooling_kwh_per_litre, 2)}
            for h, l in sorted(arrivals_by_hour.items())]},
    )
    return kpis, farm_rows, integration
