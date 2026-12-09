from Pollution.Schema.net_structs import PetriNet , NetState
from typing import List, Optional


def get_available_transitions(net: PetriNet, state: NetState) -> List[str]:
    """Returns transition IDs that are currently fireable (including downstream sink room lookahead)."""
    return [
        t_id
        for t_id in net.transitions
        if state.can_fire(net, t_id, check_downstream_room=True)
    ]

def fire_transition(
    net: PetriNet,
    state: NetState,
    transition_id: str,
    batch_size: Optional[int] = None,
    chosen_target_id: Optional[str] = None,
) -> bool:
    """Executes a decision-driven transition step without time clocks."""
    if not state.can_fire(net, transition_id, batch_size=batch_size, check_downstream_room=True):
        return False

    trans = net.transitions[transition_id]
    k = trans.n_input_milk if batch_size is None else batch_size
    energy_needed = trans.energy_for_batch(k)

    for arc in net.incoming_arcs(transition_id):
        if arc.source_id == "energy_reserve":
            continue
        consumed_milk = float(
            k if (arc.source_id == "wasted_milk" and batch_size is not None) else arc.weight
        )
        state.add_tokens(arc.source_id, -consumed_milk)

    if "energy_reserve" in net.places and energy_needed > 0:
        state.add_tokens("energy_reserve", -energy_needed)

    out_arcs = net.outgoing_arcs(transition_id)
    candidate_arcs = (
        [a for a in out_arcs if a.target_id == chosen_target_id]
        if chosen_target_id is not None
        else out_arcs
    )

    if len(candidate_arcs) > 1:
        for arc in candidate_arcs:
            target = net.places.get(arc.target_id)
            if target is None:
                continue
            if target.capacity is None or state.count(target.id) + arc.weight <= target.capacity:
                state.add_tokens(target.id, float(arc.weight))
                break
    else:
        for arc in candidate_arcs:
            target = net.places.get(arc.target_id)
            if target is None:
                continue
            out_qty = float(arc.weight)
            if transition_id == "volume_reduction" and arc.target_id == "concentrated_waste":
                out_qty = float(k) * trans.output_milk_ratio
            state.add_tokens(target.id, out_qty)

    return True
