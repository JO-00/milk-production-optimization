from data_structures  import TimedPetriNet , ArcType, NetState, can_fire , FiringError
import json
from typing import TypedDict


def is_enabled(transition_id: str, net: TimedPetriNet, marking: dict[str, int]) -> bool:
    for arc in net._in_arcs[transition_id]:
        tokens = marking.get(arc.source_id, 0)
        
        match arc.arc_type:
            case ArcType.NORMAL | ArcType.READ:
                if tokens < arc.weight:
                    return False
            case ArcType.INHIBITOR:
                if tokens >= arc.weight:
                    return False
    return True

def fire_transition(net: TimedPetriNet, state: NetState, t_id: str) -> None:
    """Atomically consumes inputs and produces outputs if preconditions hold."""
    if not can_fire(net, state, t_id):
        raise FiringError(f"Transition '{t_id}' is not enabled to fire.")

    # Safe to mutate now that all checks have passed
    for arc in net._in_arcs[t_id]:
        if arc.arc_type == ArcType.NORMAL:
            state.marking[arc.source_id] -= arc.weight

    for arc in net._out_arcs[t_id]:
        state.marking[arc.target_id] = state.marking.get(arc.target_id, 0) + arc.weight
