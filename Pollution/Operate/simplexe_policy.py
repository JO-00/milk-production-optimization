from __future__ import annotations

from typing import Dict, List, Optional
import numpy as np
from .helpers import build_incidence_matrix , _effective_transition_value

from Pollution.Schema.net_structs import ArcKind, NetState, PetriNet
from Pollution.Schema.defaults import USER_CONFIG_DICT

try:
    from scipy.optimize import Bounds, LinearConstraint, milp
    _HAS_SCIPY = True
except ImportError:
    _HAS_SCIPY = False






def solve_optimal_plan(
    net: PetriNet,
    state: NetState,
    sink_weights: Optional[Dict[str, float]],
) -> Dict[str, int]:
    """
    Computes transition firing counts `sigma` using LP/MILP (HiGHS/Simplex) with
    lookahead capacity bounds: -M0 <= C @ sigma <= Cap - M0.
    """
    place_ids = list(net.places.keys())
    transition_ids = list(net.transitions.keys())

    if not place_ids or not transition_ids:
        return {}

    p_idx = {pid: i for i, pid in enumerate(place_ids)}
    t_idx = {tid: j for j, tid in enumerate(transition_ids)}
    C = build_incidence_matrix(net, place_ids, transition_ids)
    M0 = np.array([state.count(pid) for pid in place_ids], dtype=float)

    place_vec = np.array([sink_weights.get(pid, 0.0) for pid in place_ids], dtype=float)
    energy_vec = np.array(
        [net.transitions[tid].energy_for_batch() for tid in transition_ids],
        dtype=float,
    )
    c_obj = -(place_vec @ C - energy_vec)

    lower_bound = -M0
    upper_bound = np.array(
        [
            (float(net.places[pid].capacity) - M0[i])
            if net.places[pid].capacity is not None
            else np.inf
            for i, pid in enumerate(place_ids)
        ],
        dtype=float,
    )

    if _HAS_SCIPY:
        constraints = LinearConstraint(C, lb=lower_bound, ub=upper_bound)
        var_bounds = Bounds(lb=np.zeros(len(transition_ids)), ub=np.full(len(transition_ids), np.inf))
        integrality = np.ones(len(transition_ids))

        res = milp(
            c=c_obj,
            integrality=integrality,
            bounds=var_bounds,
            constraints=constraints,
        )
        if res.success and res.x is not None:
            plan: Dict[str, int] = {}
            for tid, j in t_idx.items():
                count = int(round(res.x[j]))
                if count > 0:
                    plan[tid] = count
            return plan

    ranked = sorted(
        transition_ids,
        key=lambda tid: _effective_transition_value(net, tid, place_ids, C, t_idx, sink_weights),
        reverse=True,
    )
    return {
        tid: 1
        for tid in ranked
        if _effective_transition_value(net, tid, place_ids, C, t_idx, sink_weights) > -10.0
    }


def simplex_policy(
    net: PetriNet,
    state: NetState,
    choices: List[str],
    sink_weights: Optional[Dict[str, float]] = USER_CONFIG_DICT["sink_weights"],
) -> Optional[str]:
    """
    Returns the next fireable transition from `choices` matching the optimal plan,
    clearing downstream sink-delivery steps first when intermediate tokens exist.
    """
    if not choices:
        return None

    plan = solve_optimal_plan(net, state, sink_weights=sink_weights)

    downstream_first = sorted(
        choices,
        key=lambda tid: (0 if tid.startswith("concentrated_to_") else 1),
    )

    for tid in downstream_first:
        if plan.get(tid, 0) > 0 and state.can_fire(net, tid, check_downstream_room=True):
            return tid

    return None