"""Petites instances dont on connaît la réponse à la main."""
from collecte_fraicheur.schema import CollectionInput


def make(farms, trucks=1, capacity=10000, speed=60.0, open_time=4.5, close_time=14.0, max_trips=1,
         fixed=50.0, objective="profit", **extra):
    """Paramètres choisis pour des calculs simples :
    coût au km = 35/100 × 2.0 + 0.1 = 0.8 DT ; chauffeur 10 DT/h ; pas de détour, pas de bouchons ;
    service = 10 min + litres / 500 L/min."""
    data = {
        "farms": [{"id": f"F{n + 1}", "x": x, "y": y, "litres": l, "ready_time": r}
                  for n, (x, y, l, r) in enumerate(farms)],
        "hub": {"open_time": open_time, "close_time": close_time, "unload_min": 0},
        "fleet": {"trucks": trucks, "capacity_l": capacity, "speed_kmh": speed, "fuel_l_per_100km": 35,
                  "fuel_price": 2.0, "maintenance_per_km": 0.1, "driver_per_hour": 10, "fixed_cost": fixed,
                  "service_fixed_min": 10, "pump_l_per_min": 500, "max_trips": max_trips},
        "road": {"detour_factor": 1.0, "neighbours": None, "traffic": []},
        "prices": {"P1": 1.30, "P2": 1.10, "P3": 0.85, "purchase_price": 0.85,
                   "uncollected_penalty": 0.30, "spoiled_disposal": 0.05},
        "freshness": {"P1_max_h": 3, "P2_max_h": 6, "P3_max_h": 10},
        "solver": {"objective": objective, "time_limit": 10, "mip_gap": 0.0},
        "integration": {"litres_per_token": 1000, "cooling_kwh_per_litre": 0.02},
    }
    for section, values in extra.items():
        data[section].update(values)
    return CollectionInput.model_validate(data)
