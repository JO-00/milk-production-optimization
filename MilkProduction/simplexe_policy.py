from typing import Dict, List, Optional
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from data_structures import ArcType, ControlMode, NetState, TimedPetriNet, can_fire

# Economic value (e.g., TND) per unit delivered to final clients
CLIENT_REWARDS: Dict[str, float] = {
    "CAFES": 3.5,        # Bottled fresh milk (high margin, requires <3h milk)
    "GROCERS": 6.0,      # Raib/Yogurt or Solid Cheese
    "RESTAURANTS": 4.5,  # Raib/Yogurt
    "BAKERIES": 2.5,     # Valorized whey (by-product recovery)
}

def solve_optimal_plan(net: TimedPetriNet, state: NetState) -> Dict[str, int]:
    """
    Uses Mixed-Integer Linear Programming (Simplex + Branch-and-Bound) on the Petri net's
    incidence matrix to find the optimal firing counts for all CONTROLLABLE transitions.
    """
    place_ids = list(net.places.keys())
    p_idx = {pid: i for i, pid in enumerate(place_ids)}

    ctrl_ids = [
        tid for tid, t in net.transitions.items()
        if t.control == ControlMode.CONTROLLABLE
    ]
    t_idx = {tid: j for j, tid in enumerate(ctrl_ids)}

    num_places = len(place_ids)
    num_trans = len(ctrl_ids)

    # 1. Build Incidence Matrix C (num_places x num_trans)
    C = np.zeros((num_places, num_trans), dtype=float)
    for tid, j in t_idx.items():
        for arc in net._in_arcs[tid]:
            if arc.arc_type == ArcType.NORMAL:
                C[p_idx[arc.source_id], j] -= arc.weight
        for arc in net._out_arcs[tid]:
            C[p_idx[arc.target_id], j] += arc.weight

    # 2. Current marking vector M0
    M0 = np.array([state.count(pid) for pid in place_ids], dtype=float)

    # 3. Objective: Maximize net value of final marking M_final = M0 + C @ sigma
    # Since milp minimizes c @ sigma, we negate the rewards!
    place_weights = np.zeros(num_places, dtype=float)
    for pid, reward in CLIENT_REWARDS.items():
        if pid in p_idx:
            place_weights[p_idx[pid]] = reward

    # Small penalty on leftover intermediate goods (P5..P10) so solver finishes deliveries
    for wip_id in ["P5", "P6", "P7", "P8", "P9", "P10"]:
        if wip_id in p_idx:
            place_weights[p_idx[wip_id]] = -0.05

    # Small penalty on P3 (milk close to spoilage) to incentivize rescuing it before it hits P4
    if "P3" in p_idx:
        place_weights[p_idx["P3"]] = -1.0

    # c_obj = -(place_weights^T @ C)
    c_obj = -(place_weights @ C)

    # 4. State Equation Bounds: 0 <= M0 + C @ sigma <= Capacity
    # Rewritten as: -M0 <= C @ sigma <= Capacity - M0
    lower_bound = -M0
    upper_bound = np.array([
        (net.places[pid].capacity - M0[i]) if net.places[pid].capacity is not None else np.inf
        for i, pid in enumerate(place_ids)
    ], dtype=float)

    constraints = LinearConstraint(C, lb=lower_bound, ub=upper_bound)

    # 5. Decision variable bounds (sigma >= 0, integer)
    var_bounds = Bounds(lb=np.zeros(num_trans), ub=np.full(num_trans, np.inf))
    integrality = np.ones(num_trans)  # 1 = integer variable

    res = milp(
        c=c_obj,
        integrality=integrality,
        bounds=var_bounds,
        constraints=constraints,
    )

    if not res.success or res.x is None:
        return {}

    plan = {}
    for tid, j in t_idx.items():
        count = int(round(res.x[j]))
        if count > 0:
            plan[tid] = count
    return plan


def simplex_policy(net: TimedPetriNet, state: NetState, choices: List[str]) -> Optional[str]:
    """
    Solves for the globally optimal sequence of controllable firings at the current timestamp
    and returns the next executable transition from `choices`.
    """
    plan = solve_optimal_plan(net, state)
    if not plan:
        return None

    # Execute downstream/delivery transitions first if part of the optimal plan,
    # otherwise pick any enabled transition that the LP plan wants to fire.
    for tid in choices:
        if plan.get(tid, 0) > 0 and can_fire(net, state, tid):
            return tid

    return None
