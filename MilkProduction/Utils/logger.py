from MilkProduction.Schema import TimedPetriNet , NetState
from CommonUtils.prettifier import Color
from MilkProduction.Schema import (
    ControlMode,
    can_fire,
    get_transition_token_age
)

def print_state_snapshot(net: TimedPetriNet, state: NetState) -> None:
    clients = {"CAFES", "GROCERS", "RESTAURANTS", "BAKERIES"}
    formatted_tokens = []
    for p_id in net.places:
        qty = state.count(p_id)
        if qty > 0:
            if p_id == "P4":
                formatted_tokens.append(f"{Color.RED}{Color.BOLD}{p_id}: {qty}{Color.RESET}")
            elif p_id == "ENERGY":
                formatted_tokens.append(f"{Color.MAGENTA}{Color.BOLD}{p_id}: {qty}{Color.RESET}")
            elif p_id in clients:
                formatted_tokens.append(f"{Color.GREEN}{p_id}: {qty}{Color.RESET}")
            else:
                formatted_tokens.append(f"{Color.BLUE}{p_id}: {qty}{Color.RESET}")

    print(f"    {Color.DIM}Tokens :{Color.RESET} {{{', '.join(formatted_tokens)}}}")

    timers = []
    for t_id, trans in net.transitions.items():
        if trans.control == ControlMode.AUTONOMOUS and can_fire(net, state, t_id):
            age = get_transition_token_age(net, state, t_id)
            deadline = trans.time_interval[1]
            timers.append(f"{Color.YELLOW}{t_id}: {age:.1f}h / {deadline:.1f}h{Color.RESET}")

    if timers:
        print(f"    {Color.DIM}Clocks :{Color.RESET} {{{', '.join(timers)}}}")


def print_final_summary(net: TimedPetriNet, state: NetState) -> None:
    print(f"\n{Color.BOLD}Final Inventory & Deliveries:{Color.RESET}")
    clients = {"CAFES", "GROCERS", "RESTAURANTS", "BAKERIES"}
    for p_id, place in net.places.items():
        qty = state.count(p_id)
        if p_id == "P4":
            c = Color.RED
        elif p_id == "ENERGY":
            c = Color.MAGENTA
        elif p_id in clients:
            c = Color.GREEN
        else:
            c = Color.BLUE
        print(f"  - {c}{Color.BOLD}{p_id}{Color.RESET} ({place.name}): {c}{qty} / {place.capacity}{Color.RESET}")
