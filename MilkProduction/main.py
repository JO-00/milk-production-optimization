from typing import List, Optional
from petri_net import build_milk_net
from data_structures import (
    ControlMode,
    NetState,
    TimedPetriNet,
    can_fire,
    get_transition_token_age,
)
from scheduled_transitions import fire_transition, step_until_decision
from simplexe_policy import simplex_policy
from config_loader import load_config


class Color:
    RESET = "\033[0m"
    BOLD = "\033[1m"
    DIM = "\033[2m"
    RED = "\033[91m"
    GREEN = "\033[92m"
    YELLOW = "\033[93m"
    BLUE = "\033[94m"
    MAGENTA = "\033[95m"
    CYAN = "\033[96m"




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


def main() -> None:
    cfg = load_config()
    net = build_milk_net(cfg["capacities"])
    state = NetState()
    state.add_tokens("P1", cfg["initial_milk_income_tokens"], timestamp=0.0)
    state.add_tokens("ENERGY", cfg["initial_energy_tokens"], timestamp=0.0)

    print(f"{Color.BOLD}{Color.CYAN}=== STARTING DAIRY PETRI NET SIMULATION ==={Color.RESET}")
    print(f"{Color.CYAN}[t = {state.global_time:4.1f}h]{Color.RESET} {Color.BOLD}INITIAL STATE{Color.RESET}")
    print_state_snapshot(net, state)

    end_time = 15.0
    skip_pause = False

    while state.global_time < end_time:
        prev_time = state.global_time
        reason, fired_id = step_until_decision(
            net, state, max_time=end_time, skip_decision_pause=skip_pause
        )
        skip_pause = False

        if state.global_time > prev_time:
            dt = state.global_time - prev_time
            print(
                f"\n{Color.CYAN}--- Clock jumped: {prev_time:.1f}h -> {state.global_time:.1f}h (+{dt:.1f}h) ---{Color.RESET}"
            )

        if reason == "TIME_REACHED":
            print(f"\n{Color.BOLD}{Color.CYAN}=== SIMULATION ENDED AT t = {state.global_time:.1f}h ==={Color.RESET}")
            break

        elif reason == "AUTO_FIRED":
            trans_name = net.transitions[fired_id].name
            badge_color = Color.RED if "Spoil" in trans_name else Color.YELLOW
            print(
                f"{Color.CYAN}[t = {state.global_time:4.1f}h]{Color.RESET} "
                f"{badge_color}{Color.BOLD}[AUTO FIRED]{Color.RESET} {badge_color}{trans_name}{Color.RESET}"
            )
            print_state_snapshot(net, state)

        elif reason == "DECISION_READY":
            choices = state.get_available_decisions(net)
            chosen = simplex_policy(net, state, choices)

            if chosen is not None:
                trans_name = net.transitions[chosen].name
                fire_transition(net, state, chosen)
                print(
                    f"{Color.CYAN}[t = {state.global_time:4.1f}h]{Color.RESET} "
                    f"{Color.GREEN}{Color.BOLD}[SIMPLEX ACTION]{Color.RESET} Fired -> {Color.GREEN}{trans_name}{Color.RESET}"
                )
                print_state_snapshot(net, state)
            else:
                print(
                    f"{Color.DIM}[t = {state.global_time:4.1f}h] [WAIT] Optimal plan complete for this timestamp{Color.RESET}"
                )
                skip_pause = True
    print(f"\n{Color.BOLD}Final Inventory & Deliveries:{Color.RESET}")
    clients = {"CAFES", "GROCERS", "RESTAURANTS", "BAKERIES"}
    for p_id, place in net.places.items():
        qty = state.count(p_id)
        if qty > 0:
            if p_id == "P4":
                c = Color.RED
            elif p_id == "ENERGY":
                c = Color.MAGENTA
            elif p_id in clients:
                c = Color.GREEN
            else:
                c = Color.BLUE
            print(f"  - {c}{Color.BOLD}{p_id}{Color.RESET} ({place.name}): {c}{qty} / {place.capacity}{Color.RESET}")


if __name__ == "__main__":
    main()
