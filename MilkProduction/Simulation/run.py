from typing import List, Optional
from MilkProduction.Schema import (
    TimedPetriNet,
    NetState,
    defaults

)
from .input_parser import prompt_user_choice
from MilkProduction.Operate.simplexe_policy import simplex_policy
from CommonUtils.prettifier import Color
from MilkProduction.Utils.logger import print_state_snapshot , print_final_summary
from MilkProduction.Operate.scheduled_transitions import step_until_decision, fire_transition


def resolve_decision(
    net: TimedPetriNet, state: NetState, choices: List[str], mode: str, client_rewards : dict[str,float]
) -> tuple[Optional[str], str, str]:
    """Resolves the decision based on the active mode and returns (chosen_id, action_label, wait_msg)."""
    if mode == "simplex":
        chosen = simplex_policy(net, state, choices, client_rewards)
        return chosen, "[SIMPLEX ACTION]", "[WAIT] Optimal plan complete for this timestamp"

    # Both 'simulation' and 'hybrid' prompt the user first
    chosen = prompt_user_choice(net, state, choices, allow_simplex=(mode == "hybrid"))

    if mode == "hybrid" and chosen == "SIMPLEX":
        chosen = simplex_policy(net, state, choices,client_rewards)
        return chosen, "[HYBRID -> SIMPLEX]", "[WAIT] Simplex recommends waiting at this timestamp"

    return chosen, "[USER ACTION]", "[WAIT] User skipped turn for this timestamp"


def run_simulation(
        net: TimedPetriNet, 
        state: NetState, 
        mode: str, 
        end_time: float = 15.0,
        client_rewards : dict[str,float] = defaults.CLIENT_REWARDS
) -> None:
    mode_titles = {
        "simplex": "SIMPLEX AUTOPILOT",
        "simulation": "INTERACTIVE SIMULATION",
        "hybrid": "HYBRID MODE (USER + SIMPLEX ASSIST)",
    }
    print(f"{Color.BOLD}{Color.CYAN}=== STARTING DAIRY PETRI NET ({mode_titles[mode]}) ==={Color.RESET}")
    print(f"{Color.CYAN}[t = {state.global_time:4.1f}h]{Color.RESET} {Color.BOLD}INITIAL STATE{Color.RESET}")
    print_state_snapshot(net, state)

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
            chosen, action_label, wait_msg = resolve_decision(net, state, choices, mode, client_rewards)

            if chosen is not None:
                trans_name = net.transitions[chosen].name
                fire_transition(net, state, chosen)
                print(
                    f"{Color.CYAN}[t = {state.global_time:4.1f}h]{Color.RESET} "
                    f"{Color.GREEN}{Color.BOLD}{action_label}{Color.RESET} Fired -> {Color.GREEN}{trans_name}{Color.RESET}"
                )
                print_state_snapshot(net, state)
            else:
                print(
                    f"{Color.DIM}[t = {state.global_time:4.1f}h] {wait_msg}{Color.RESET}"
                )
                skip_pause = True

    print_final_summary(net, state)
