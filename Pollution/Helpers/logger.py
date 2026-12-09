from __future__ import annotations


from CommonUtils.prettifier import Color  
from Pollution.Schema import NetState, PetriNet  

SINKS = {"animal_feed", "land_applied", "industrial_fat", "wastewater", "direct_discharge"}


def _place_color(place_id: str, is_sink: bool) -> str:
    if place_id == "energy_reserve":
        return f"{Color.MAGENTA}{Color.BOLD}"
    if place_id == "wasted_milk":
        return f"{Color.YELLOW}{Color.BOLD}"
    if place_id == "concentrated_waste":
        return f"{Color.RED}"
    if place_id in SINKS or is_sink:
        return f"{Color.GREEN}{Color.BOLD}"
    return f"{Color.BLUE}"


def print_state_snapshot(net: PetriNet, state: NetState, step: int) -> None:
    parts = []
    for p_id, place in net.places.items():
        qty = state.count(p_id)
        if qty > 0:
            c = _place_color(p_id, place.is_sink)
            parts.append(f"{c}{p_id}: {qty:g}{Color.RESET}")
    joined = ", ".join(parts)
    print(f"  {Color.DIM}[Step {step}]{Color.RESET} Tokens -> {{{joined}}}")


def print_final_summary(net: PetriNet, state: NetState) -> None:
    print()
    print(f"{Color.BOLD}{Color.CYAN}=== Final State & Sink Capacities ==={Color.RESET}")
    for p_id, place in net.places.items():
        qty = state.count(p_id)
        cap_str = f"{place.capacity}" if place.capacity is not None else "unbounded"
        c = _place_color(p_id, place.is_sink)
        print(
            f"  - {c}{Color.BOLD}{p_id}{Color.RESET} ({place.label}): "
            f"{c}{qty:g} / {cap_str}{Color.RESET}"
        )