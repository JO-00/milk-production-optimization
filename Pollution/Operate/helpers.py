import numpy as np
from Pollution.Schema import PetriNet, ArcKind 
from typing import List, Dict


def build_incidence_matrix(
    net: PetriNet,
    place_ids: List[str],
    transition_ids: List[str],
) -> np.ndarray:
    """Builds incidence matrix C of shape (num_places, num_transitions)."""
    p_idx = {pid: i for i, pid in enumerate(place_ids)}
    t_idx = {tid: j for j, tid in enumerate(transition_ids)}
    C = np.zeros((len(place_ids), len(transition_ids)), dtype=float)

    for tid, j in t_idx.items():
        trans = net.transitions[tid]
        for arc in net.incoming_arcs(tid):
            if arc.kind == ArcKind.NORMAL and arc.source_id in p_idx:
                C[p_idx[arc.source_id], j] -= float(arc.weight)
        for arc in net.outgoing_arcs(tid):
            if arc.target_id in p_idx:
                out_w = float(arc.weight)
                if tid == "volume_reduction" and arc.target_id == "concentrated_waste":
                    out_w = float(trans.n_input_milk) * trans.output_milk_ratio
                C[p_idx[arc.target_id], j] += out_w

    return C


def _effective_transition_value(
    net: PetriNet,
    tid: str,
    place_ids: List[str],
    C: np.ndarray,
    t_idx: Dict[str, int],
    weights: Dict[str, float],
) -> float:
    """Net objective value of firing transition `tid` once (sink score minus energy cost)."""
    j = t_idx[tid]
    trans = net.transitions[tid]
    col = C[:, j]
    flow_score = sum(weights.get(pid, 0.0) * col[i] for i, pid in enumerate(place_ids))
    return flow_score - trans.energy_for_batch()
