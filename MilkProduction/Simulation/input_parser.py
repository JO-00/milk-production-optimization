from typing import Optional
from MilkProduction.Schema import (
    ControlMode,
    NetState,
    TimedPetriNet,
    can_fire,
    get_transition_token_age,
)
from CommonUtils.prettifier import Color


def _display_current_state(net: TimedPetriNet, state: NetState) -> None:
    """Prints a compact snapshot of current tokens and active clocks for the user."""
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

    print(f"\n    {Color.CYAN}[t = {state.global_time:4.1f}h]{Color.RESET} {Color.BOLD}Current State{Color.RESET}")
    print(f"    {Color.DIM}Tokens :{Color.RESET} {{{', '.join(formatted_tokens)}}}")

    timers = []
    for t_id, trans in net.transitions.items():
        if trans.control == ControlMode.AUTONOMOUS and can_fire(net, state, t_id):
            age = get_transition_token_age(net, state, t_id)
            deadline = trans.time_interval[1]
            timers.append(f"{Color.YELLOW}{t_id}: {age:.1f}h / {deadline:.1f}h{Color.RESET}")

    if timers:
        print(f"    {Color.DIM}Clocks :{Color.RESET} {{{', '.join(timers)}}}")


def prompt_user_choice(
    net: TimedPetriNet,
    state: NetState,
    choices: list[str],
    allow_simplex: bool = False,
) -> Optional[str]:
    if not choices:
        return None

    _display_current_state(net, state)

    print(f"    {Color.BOLD}Available Decisions:{Color.RESET}")
    for idx, t_id in enumerate(choices, start=1):
        trans_name = net.transitions[t_id].name
        print(f"      {Color.CYAN}[{idx}]{Color.RESET} {trans_name} {Color.DIM}({t_id}){Color.RESET}")

    print(f"      {Color.YELLOW}[0 / w]{Color.RESET} Wait / advance clock")
    if allow_simplex:
        print(f"      {Color.MAGENTA}[s]{Color.RESET} Delegate to Simplex solver")

    while True:
        raw = input(f"    {Color.BOLD}Select action:{Color.RESET} ").strip().lower()

        if raw in ("", "0", "w", "wait"):
            return None

        if allow_simplex and raw in ("s", "simplex", "auto"):
            return "SIMPLEX"

        if raw in ("q", "quit", "exit"):
            raise KeyboardInterrupt("Simulation stopped by user.")

        if raw.isdigit():
            idx = int(raw)
            if 1 <= idx <= len(choices):
                return choices[idx - 1]

        # Also allow typing the exact transition ID (case-insensitive)
        for t_id in choices:
            if raw == t_id.lower():
                return t_id

        extra_hint = ", s for simplex" if allow_simplex else ""
        print(f"    {Color.RED}Invalid selection. Enter 1-{len(choices)}, 0/w to wait{extra_hint}, or q to quit.{Color.RESET}")
