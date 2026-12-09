from typing import Dict, List
from MilkProduction.Schema import NetState, TimedPetriNet, defaults
from MilkProduction.Simulation.engine import SimulationEngine
from MilkProduction.Simulation.input_parser import prompt_user_choice
from MilkProduction.Utils.logger import print_final_summary, print_state_snapshot
from CommonUtils.prettifier import Color


def _render_events(net: TimedPetriNet, state: NetState, events: List[Dict]) -> None:
    labels = {
        "SIMPLEX": ("[SIMPLEX ACTION]", "[WAIT] Optimal plan complete for this timestamp"),
        "HYBRID_SIMPLEX": ("[HYBRID -> SIMPLEX]", "[WAIT] Simplex recommends waiting at this timestamp"),
        "USER": ("[USER ACTION]", "[WAIT] User skipped turn for this timestamp"),
    }

    for ev in events:
        etype = ev["type"]
        if etype == "CLOCK_JUMP":
            print(
                f"\n{Color.CYAN}--- Clock jumped: {ev['from_time']:.1f}h -> {ev['to_time']:.1f}h (+{ev['dt']:.1f}h) ---{Color.RESET}"
            )
        elif etype == "TIME_REACHED":
            print(f"\n{Color.BOLD}{Color.CYAN}=== SIMULATION ENDED AT t = {ev['time']:.1f}h ==={Color.RESET}")
        elif etype == "AUTO_FIRED":
            badge_color = Color.RED if "Spoil" in ev["transition_name"] else Color.YELLOW
            print(
                f"{Color.CYAN}[t = {ev['time']:4.1f}h]{Color.RESET} "
                f"{badge_color}{Color.BOLD}[AUTO FIRED]{Color.RESET} {badge_color}{ev['transition_name']}{Color.RESET}"
            )
            print_state_snapshot(net, state)
        elif etype == "ACTION_FIRED":
            badge, _ = labels[ev["source"]]
            print(
                f"{Color.CYAN}[t = {ev['time']:4.1f}h]{Color.RESET} "
                f"{Color.GREEN}{Color.BOLD}{badge}{Color.RESET} Fired -> {Color.GREEN}{ev['transition_name']}{Color.RESET}"
            )
            print_state_snapshot(net, state)
        elif etype == "WAIT":
            _, wait_msg = labels[ev["source"]]
            print(f"{Color.DIM}[t = {ev['time']:4.1f}h] {wait_msg}{Color.RESET}")


def run_simulation(
    net: TimedPetriNet,
    state: NetState,
    mode: str,
    end_time: float = 15.0,
    client_rewards: dict[str, float] = defaults.CLIENT_REWARDS,
) -> None:
    mode_titles = {
        "simplex": "SIMPLEX AUTOPILOT",
        "simulation": "INTERACTIVE SIMULATION",
        "hybrid": "HYBRID MODE (USER + SIMPLEX ASSIST)",
    }
    print(f"{Color.BOLD}{Color.CYAN}=== STARTING DAIRY PETRI NET ({mode_titles[mode]}) ==={Color.RESET}")
    print(f"{Color.CYAN}[t = {state.global_time:4.1f}h]{Color.RESET} {Color.BOLD}INITIAL STATE{Color.RESET}")
    print_state_snapshot(net, state)

    engine = SimulationEngine(net, state, mode=mode, end_time=end_time, client_rewards=client_rewards)
    events = engine.advance()
    _render_events(net, state, events)

    while engine.awaiting_user and not engine.is_finished:
        choices = state.get_available_decisions(net)
        chosen = prompt_user_choice(net, state, choices, allow_simplex=(mode == "hybrid"))
        events = engine.submit_action(chosen)
        _render_events(net, state, events)

    print_final_summary(net, state)
