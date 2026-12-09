from collections.abc import Mapping
from .data_structures import Arc, ControlMode, Place, TimedPetriNet, Transition
from CommonUtils.prettifier import Color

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


def build_milk_net(
    initial_milk_supply : int,
    initial_energy_supply: int,
    capacities: Mapping[str, int] | None = None,
    aging_hours: Mapping[str, float] | None = None,
    energy_costs: Mapping[str, int] | None = None,
) -> TimedPetriNet:
    caps = {**DEFAULT_CAPACITIES, **(capacities or {})}
    aging = {**DEFAULT_AGING_HOURS, **(aging_hours or {})}
    costs = {**DEFAULT_ENERGY_COSTS, **(energy_costs or {})}

    milk_stages = ("P1", "P2", "P3", "P4")
    min_milk_cap = min(caps[p] for p in milk_stages)

    if initial_milk_supply > min_milk_cap:
        bottleneck_stage = min(milk_stages, key=lambda p: caps[p])
        raise ValueError(
            f"{Color.YELLOW}Encountered Config Error: {Color.RESET}"
            f"{Color.RED}initial milk supply ({initial_milk_supply} units) cannot exceed "
            f"the smallest milk stage capacity ({bottleneck_stage}: {min_milk_cap} units){Color.RESET}"
        )

    if initial_energy_supply > caps["ENERGY"]:
        raise ValueError(
            f"{Color.YELLOW}Encountered Config Error: {Color.RESET}"
            f"{Color.RED}initial energy supply ({initial_energy_supply} units) cannot exceed "
            f"ENERGY capacity ({caps['ENERGY']} units){Color.RESET}"
        )

    net = TimedPetriNet()
    
    for place_id, label in PLACE_SPECS:
        net.add_place(Place(place_id, label, capacity=caps[place_id]))

    # Autonomous Transitions (Clock-driven Spoilage: P1 -> P2 -> P3 -> P4)
    t1_2 = aging["P1_to_P2"]
    t2_3 = aging["P2_to_P3"]
    t3_4 = aging["P3_to_P4"]

    auto_transitions = [
        Transition("T_age_P1_P2", f"Age P1 -> P2 ({t1_2:g}h)", ControlMode.AUTONOMOUS, (t1_2, t1_2)),
        Transition("T_age_P2_P3", f"Age P2 -> P3 ({t2_3:g}h)", ControlMode.AUTONOMOUS, (t2_3, t2_3)),
        Transition("T_age_P3_P4", f"Spoil P3 -> P4 ({t3_4:g}h)", ControlMode.AUTONOMOUS, (t3_4, t3_4)),
    ]
    for t in auto_transitions:
        net.add_transition(t)

    net.add_arc(Arc("P1", "T_age_P1_P2", 1))
    net.add_arc(Arc("T_age_P1_P2", "P2", 1))

    net.add_arc(Arc("P2", "T_age_P2_P3", 1))
    net.add_arc(Arc("T_age_P2_P3", "P3", 1))

    net.add_arc(Arc("P3", "T_age_P3_P4", 1))
    net.add_arc(Arc("T_age_P3_P4", "P4", 1))

    # Controllable Transitions (Production & Distribution)
    e_bottle = costs["bottle"]
    e_ferment = costs["ferment"]
    e_cheese = costs["cheese"]
    e_whey = costs["whey"]

    ctrl_transitions = [
        Transition("T_bottle_P1", f"Bottle Fresh Milk (P1 + {e_bottle}E -> P5)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_sell_cafes", "Deliver to Cafés (P5 -> Cafés)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),

        Transition("T_ferment_P1", f"Make Raib/Yogurt from P1 (P1 + {e_ferment}E -> P6)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_ferment_P2", f"Make Raib/Yogurt from P2 (P2 + {e_ferment}E -> P6)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_sell_grocers_P6", "Deliver Raib/Yogurt to Grocers", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_sell_resto_P6", "Deliver Raib/Yogurt to Restaurants", ControlMode.CONTROLLABLE, (0.0, float("inf"))),

        Transition("T_route_cheese_P1", "Send P1 to Cheese Vat (P1 -> P7)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_route_cheese_P2", "Send P2 to Cheese Vat (P2 -> P7)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_route_cheese_P3", "Send P3 to Cheese Vat (P3 -> P7)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_make_cheese", f"Process Cheese (4 P7 + {e_cheese}E -> 1 P8 + 3 P9)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),

        Transition("T_sell_grocers_P8", "Deliver Solid Cheese to Grocers", ControlMode.CONTROLLABLE, (0.0, float("inf"))),

        Transition("T_valorize_whey", f"Valorize Whey (P9 + {e_whey}E -> P10)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_sell_bakeries", "Deliver Valorized Whey to Bakeries", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
    ]
    for t in ctrl_transitions:
        net.add_transition(t)

    # --- Bottling ---
    net.add_arc(Arc("P1", "T_bottle_P1", 1))
    if e_bottle > 0:
        net.add_arc(Arc("ENERGY", "T_bottle_P1", e_bottle))
    net.add_arc(Arc("T_bottle_P1", "P5", 1))

    net.add_arc(Arc("P5", "T_sell_cafes", 1))
    net.add_arc(Arc("T_sell_cafes", "CAFES", 1))

    # --- Raib & Yogurt ---
    net.add_arc(Arc("P1", "T_ferment_P1", 1))
    if e_ferment > 0:
        net.add_arc(Arc("ENERGY", "T_ferment_P1", e_ferment))
    net.add_arc(Arc("T_ferment_P1", "P6", 1))

    net.add_arc(Arc("P2", "T_ferment_P2", 1))
    if e_ferment > 0:
        net.add_arc(Arc("ENERGY", "T_ferment_P2", e_ferment))
    net.add_arc(Arc("T_ferment_P2", "P6", 1))

    net.add_arc(Arc("P6", "T_sell_grocers_P6", 1))
    net.add_arc(Arc("T_sell_grocers_P6", "GROCERS", 1))
    net.add_arc(Arc("P6", "T_sell_resto_P6", 1))
    net.add_arc(Arc("T_sell_resto_P6", "RESTAURANTS", 1))

    # --- Cheese Routing (0 Energy to move into vat) ---
    net.add_arc(Arc("P1", "T_route_cheese_P1", 1))
    net.add_arc(Arc("T_route_cheese_P1", "P7", 1))
    net.add_arc(Arc("P2", "T_route_cheese_P2", 1))
    net.add_arc(Arc("T_route_cheese_P2", "P7", 1))
    net.add_arc(Arc("P3", "T_route_cheese_P3", 1))
    net.add_arc(Arc("T_route_cheese_P3", "P7", 1))

    # --- Cheese Processing ---
    net.add_arc(Arc("P7", "T_make_cheese", 4))
    if e_cheese > 0:
        net.add_arc(Arc("ENERGY", "T_make_cheese", e_cheese))
    net.add_arc(Arc("T_make_cheese", "P8", 1))
    net.add_arc(Arc("T_make_cheese", "P9", 3))

    net.add_arc(Arc("P8", "T_sell_grocers_P8", 1))
    net.add_arc(Arc("T_sell_grocers_P8", "GROCERS", 1))

    # --- Whey Valorization ---
    net.add_arc(Arc("P9", "T_valorize_whey", 1))
    if e_whey > 0:
        net.add_arc(Arc("ENERGY", "T_valorize_whey", e_whey))
    net.add_arc(Arc("T_valorize_whey", "P10", 1))

    net.add_arc(Arc("P10", "T_sell_bakeries", 1))
    net.add_arc(Arc("T_sell_bakeries", "BAKERIES", 1))

    return net
