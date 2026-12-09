from typing import Optional, Tuple
from MilkProduction.Schema import (
    ArcType,
    ControlMode,
    FiringError,
    NetState,
    TimedPetriNet,
    can_fire,
    get_transition_token_age,
)


def fire_transition(net: TimedPetriNet, state: NetState, t_id: str) -> None:
    """Atomically consumes the oldest input tokens (FIFO) and produces fresh output tokens."""
    if not can_fire(net, state, t_id):
        raise FiringError(f"Transition '{t_id}' cannot fire.")

    # Consume oldest tokens first
    for arc in net._in_arcs[t_id]:
        if arc.arc_type == ArcType.NORMAL:
            del state.marking[arc.source_id][: arc.weight]

    # Produce new tokens stamped with the current global_time
    for arc in net._out_arcs[t_id]:
        state.add_tokens(arc.target_id, arc.weight, timestamp=state.global_time)


def step_until_decision(
    net: TimedPetriNet,
    state: NetState,
    max_time: Optional[float] = None,
    skip_decision_pause: bool = False,
) -> Tuple[str, Optional[str]]:
    """
    Advances simulation to the next event:
    1. ("DECISION_READY", None): Controllable transition(s) available (unless skipped).
    2. ("AUTO_FIRED", t_id): Next autonomous transition fired when its oldest token reached deadline.
    3. ("TIME_REACHED", None): max_time reached with no earlier autonomous events.
    """
    if not skip_decision_pause and state.get_available_decisions(net):
        return ("DECISION_READY", None)

    candidates = []
    for t_id, trans in net.transitions.items():
        if trans.control == ControlMode.AUTONOMOUS and can_fire(net, state, t_id):
            age = get_transition_token_age(net, state, t_id)
            deadline = trans.time_interval[1]
            wait = max(0.0, deadline - age)
            candidates.append((wait, -trans.priority, t_id))

    if not candidates:
        if max_time is not None and max_time > state.global_time:
            state.global_time = max_time
        return ("TIME_REACHED", None)

    candidates.sort()
    wait, _, winner_id = candidates[0]

    if max_time is not None and state.global_time + wait > max_time:
        state.global_time = max_time
        return ("TIME_REACHED", None)

    state.global_time += wait
    fire_transition(net, state, winner_id)
    return ("AUTO_FIRED", winner_id)
