DEFAULT_CAPACITIES: dict[str, int] = {
    "P1": 50,
    "P2": 50,
    "P3": 50,
    "P4": 100,
    "P5": 20,
    "P6": 25,
    "P7": 16,
    "P8": 10,
    "P9": 30,
    "P10": 20,
    "ENERGY": 150,
    "CAFES": 15,
    "GROCERS": 20,
    "RESTAURANTS": 15,
    "BAKERIES": 15,
}

DEFAULT_AGING_HOURS: dict[str, float] = {
    "P1_to_P2": 3.0,
    "P2_to_P3": 3.0,
    "P3_to_P4": 4.0,
}

DEFAULT_ENERGY_COSTS: dict[str, int] = {
    "bottle": 1,
    "ferment": 2,
    "cheese": 6,
    "whey": 3,
}

PLACE_SPECS: list[tuple[str, str]] = [
    ("P1", "Milk < 3h (Fresh)"),
    ("P2", "Milk 3-6h"),
    ("P3", "Milk 6-10h"),
    ("P4", "Spoiled Milk"),
    ("P5", "Bottled Fresh Milk"),
    ("P6", "Raib & Yogurt"),
    ("P7", "Cheese Decision Vat"),
    ("P8", "Solid Cheese (kg)"),
    ("P9", "Liquid Raw Whey (L)"),
    ("P10", "Valorized Whey"),
    ("ENERGY", "Available Energy (0.1 kWh units)"),
    ("CAFES", "Cafés Demand"),
    ("GROCERS", "Grocers Demand"),
    ("RESTAURANTS", "Restaurants Demand"),
    ("BAKERIES", "Bakeries Demand"),
]


# Economic value (e.g., TND) per unit delivered to final clients
CLIENT_REWARDS: dict[str, float] = {
    "CAFES": 3.5,        # Bottled fresh milk (high margin, requires <3h milk)
    "GROCERS": 6.0,      # Raib/Yogurt or Solid Cheese
    "RESTAURANTS": 4.5,  # Raib/Yogurt
    "BAKERIES": 2.5,     # Valorized whey (by-product recovery)
}
