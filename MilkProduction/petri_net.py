from data_structures import Arc, ControlMode, Place, TimedPetriNet, Transition


def build_milk_net() -> TimedPetriNet:
    net = TimedPetriNet()

    # Places (Everything capped by capacity)
    places = [
        Place("P1", "Milk < 3h (Fresh)", capacity=50),
        Place("P2", "Milk 3-6h", capacity=50),
        Place("P3", "Milk 6-10h", capacity=50),
        Place("P4", "Spoiled Milk", capacity=100),
        Place("P5", "Bottled Fresh Milk", capacity=20),
        Place("P6", "Raib & Yogurt", capacity=25),
        Place("P7", "Cheese Decision Vat", capacity=16),
        Place("P8", "Solid Cheese (kg)", capacity=10),
        Place("P9", "Liquid Raw Whey (L)", capacity=30),
        Place("P10", "Valorized Whey", capacity=20),
        Place("ENERGY", "Available Energy (0.1 kWh units)", capacity=100),
        Place("CAFES", "Cafés Demand", capacity=15),
        Place("GROCERS", "Grocers Demand", capacity=20),
        Place("RESTAURANTS", "Restaurants Demand", capacity=15),
        Place("BAKERIES", "Bakeries Demand", capacity=15),
    ]
    for p in places:
        net.add_place(p)

    # Autonomous Transitions (Clock-driven Spoilage: P1 -> P2 -> P3 -> P4)
    auto_transitions = [
        Transition("T_age_P1_P2", "Age P1 -> P2 (3h)", ControlMode.AUTONOMOUS, (3.0, 3.0)),
        Transition("T_age_P2_P3", "Age P2 -> P3 (3h)", ControlMode.AUTONOMOUS, (3.0, 3.0)),
        Transition("T_age_P3_P4", "Spoil P3 -> P4 (4h)", ControlMode.AUTONOMOUS, (4.0, 4.0)),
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
    ctrl_transitions = [
        Transition("T_bottle_P1", "Bottle Fresh Milk (P1 + 1E -> P5)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_sell_cafes", "Deliver to Cafés (P5 -> Cafés)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),

        Transition("T_ferment_P1", "Make Raib/Yogurt from P1 (P1 + 2E -> P6)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_ferment_P2", "Make Raib/Yogurt from P2 (P2 + 2E -> P6)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_sell_grocers_P6", "Deliver Raib/Yogurt to Grocers", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_sell_resto_P6", "Deliver Raib/Yogurt to Restaurants", ControlMode.CONTROLLABLE, (0.0, float("inf"))),

        Transition("T_route_cheese_P1", "Send P1 to Cheese Vat (P1 -> P7)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_route_cheese_P2", "Send P2 to Cheese Vat (P2 -> P7)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_route_cheese_P3", "Send P3 to Cheese Vat (P3 -> P7)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_make_cheese", "Process Cheese (4 P7 + 6E -> 1 P8 + 3 P9)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),

        Transition("T_sell_grocers_P8", "Deliver Solid Cheese to Grocers", ControlMode.CONTROLLABLE, (0.0, float("inf"))),

        Transition("T_valorize_whey", "Valorize Whey (P9 + 3E -> P10)", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
        Transition("T_sell_bakeries", "Deliver Valorized Whey to Bakeries", ControlMode.CONTROLLABLE, (0.0, float("inf"))),
    ]
    for t in ctrl_transitions:
        net.add_transition(t)

    # --- Bottling (1 Energy) ---
    net.add_arc(Arc("P1", "T_bottle_P1", 1))
    net.add_arc(Arc("ENERGY", "T_bottle_P1", 1))
    net.add_arc(Arc("T_bottle_P1", "P5", 1))

    net.add_arc(Arc("P5", "T_sell_cafes", 1))
    net.add_arc(Arc("T_sell_cafes", "CAFES", 1))

    # --- Raib & Yogurt (2 Energy) ---
    net.add_arc(Arc("P1", "T_ferment_P1", 1))
    net.add_arc(Arc("ENERGY", "T_ferment_P1", 2))
    net.add_arc(Arc("T_ferment_P1", "P6", 1))

    net.add_arc(Arc("P2", "T_ferment_P2", 1))
    net.add_arc(Arc("ENERGY", "T_ferment_P2", 2))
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

    # --- Cheese Processing (4 P7 + 6 Energy -> 1 P8 + 3 P9) ---
    net.add_arc(Arc("P7", "T_make_cheese", 4))
    net.add_arc(Arc("ENERGY", "T_make_cheese", 6))
    net.add_arc(Arc("T_make_cheese", "P8", 1))
    net.add_arc(Arc("T_make_cheese", "P9", 3))

    net.add_arc(Arc("P8", "T_sell_grocers_P8", 1))
    net.add_arc(Arc("T_sell_grocers_P8", "GROCERS", 1))

    # --- Whey Valorization (3 Energy per liter) ---
    net.add_arc(Arc("P9", "T_valorize_whey", 1))
    net.add_arc(Arc("ENERGY", "T_valorize_whey", 3))
    net.add_arc(Arc("T_valorize_whey", "P10", 1))

    net.add_arc(Arc("P10", "T_sell_bakeries", 1))
    net.add_arc(Arc("T_sell_bakeries", "BAKERIES", 1))

    return net
