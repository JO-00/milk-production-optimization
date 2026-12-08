from scipy.optimize import milp, LinearConstraint, Bounds

from Models import *
import numpy as np

from guessStaffComposition import check_pattern, SLOTS, coverage_matrix, admissible_patterns


def allowed_overtime_shifts_on_rest(pattern: str) -> set[str]:
    """Shifts (A, B, C) autorisés en heure supplémentaire sur le jour R sans violer 'pas de A après C'."""
    r_idx = pattern.index("R")
    prev_shift = pattern[(r_idx - 1) % 7]
    next_shift = pattern[(r_idx + 1) % 7]

    allowed = set()
    for s in SHIFTS:
        if FORBID_A_AFTER_C:
            if s == "A" and prev_shift == "C":
                continue
            if s == "C" and next_shift == "A":
                continue
        allowed.add(s)
    return allowed


def has_structural_overtime_deadlock(
    pattern: str,
    roles: list[Role],
    current_counts: dict[str, int],
    options: StaffingOptions,
) -> bool:
    """Détecte en O(1) si un manque tombe sur un shift interdit en HS sur ce pattern (ex: C avec AABBCCR)."""
    allowed_overtime = allowed_overtime_shifts_on_rest(pattern)
    if len(allowed_overtime) == 3:
        return False

    availability = options.availability()
    for role in roles:
        req_per_slot = int(np.ceil(role.required / availability))
        if 7 * req_per_slot > 2 * current_counts[role.name]:
            return True
    return False


def _build_decision_variables(
    pattern: str,
    roles: list[Role],
    employees: list[Employee],
    options: StaffingOptions,
    allow_adjustments: bool,
) -> tuple[dict, dict, dict, np.ndarray, Bounds, np.ndarray]:
    """Step 1: Define x (start days), y (overtime on rest day), and h (new hires)."""
    role_map = {r.name: r for r in roles}
    role_names = [r.name for r in roles]
    allowed_ot_shifts = allowed_overtime_shifts_on_rest(pattern)
    shifts_per_month = 6.0 * options.weeks_per_month
    rest_offset = pattern.index("R")

    c_obj, lb_vars, ub_vars, integrality = [], [], [], []
    x_idx, y_idx, h_idx = {}, {}, {}

    # x[e, d]: employee e starts cycle on weekday d
    for e in range(len(employees)):
        for d in range(7):
            x_idx[(e, d)] = len(c_obj)
            c_obj.append(0.0)
            lb_vars.append(0.0)
            ub_vars.append(1.0)
            integrality.append(1)

    if not allow_adjustments:
        return x_idx, y_idx, h_idx, np.array(c_obj), Bounds(lb_vars, ub_vars), np.array(integrality)

    # y[e, d, slot_idx, r_idx]: 1 overtime shift on rest day R
    for e, emp in enumerate(employees):
        if not emp.can_overtime:
            continue
        emp_role = role_map[emp.role]
        coverable = [emp.role] + (emp_role.can_cover if options.allow_substitution else [])
        coverable_indices = [role_names.index(rn) for rn in coverable if rn in role_map]
        ot_cost = (emp.salary / shifts_per_month) * options.overtime_multiplier * options.weeks_per_month

        for d in range(7):
            rest_day = (d + rest_offset) % 7
            for shift in allowed_ot_shifts:
                slot_idx = rest_day * 3 + SHIFTS.index(shift)
                for r_idx in coverable_indices:
                    y_idx[(e, d, slot_idx, r_idx)] = len(c_obj)
                    c_obj.append(ot_cost)
                    lb_vars.append(0.0)
                    ub_vars.append(1.0)
                    integrality.append(1)

    # h[r_idx, d]: new hires for role r_idx starting on weekday d
    for r_idx, role in enumerate(roles):
        for d in range(7):
            h_idx[(r_idx, d)] = len(c_obj)
            c_obj.append(role.salary)
            lb_vars.append(0.0)
            ub_vars.append(np.inf)
            integrality.append(1)

    return x_idx, y_idx, h_idx, np.array(c_obj), Bounds(lb_vars, ub_vars), np.array(integrality)


def _build_constraints(
    pattern: str,
    roles: list[Role],
    employees: list[Employee],
    options: StaffingOptions,
    x_idx: dict,
    y_idx: dict,
    h_idx: dict,
    num_vars: int,
) -> LinearConstraint:
    """Step 2: Build C1 (unique start day), C2 (1 OT shift/week max), and C3 (21-slot coverage)."""
    cov_21 = coverage_matrix(pattern)
    availability = options.availability()
    rows_A, rows_lb, rows_ub = [], [], []

    # C1: Each employee gets exactly 1 start day
    for e in range(len(employees)):
        row = np.zeros(num_vars)
        for d in range(7):
            row[x_idx[(e, d)]] = 1.0
        rows_A.append(row)
        rows_lb.append(1.0)
        rows_ub.append(1.0)

    # C2: At most 1 overtime shift per week on the employee's chosen start day
    if y_idx:
        for e in range(len(employees)):
            for d in range(7):
                matching_y = [v for (ee, dd, _, _), v in y_idx.items() if ee == e and dd == d]
                if matching_y:
                    row = np.zeros(num_vars)
                    row[x_idx[(e, d)]] = -1.0
                    for v in matching_y:
                        row[v] = 1.0
                    rows_A.append(row)
                    rows_lb.append(-np.inf)
                    rows_ub.append(0.0)

    # C3: Minimum required staff on all 21 slots for each role
    for r_idx, role in enumerate(roles):
        req = role.required / availability
        for slot_idx in range(21):
            row = np.zeros(num_vars)
            for e, emp in enumerate(employees):
                if emp.role == role.name:
                    for d in range(7):
                        if cov_21[slot_idx, d] > 0:
                            row[x_idx[(e, d)]] += 1.0
            if h_idx:
                for d in range(7):
                    if cov_21[slot_idx, d] > 0:
                        row[h_idx[(r_idx, d)]] += 1.0
            for (e, d, s_idx, rr_idx), v in y_idx.items():
                if s_idx == slot_idx and rr_idx == r_idx:
                    row[v] += 1.0

            rows_A.append(row)
            rows_lb.append(req)
            rows_ub.append(np.inf)

    return LinearConstraint(np.array(rows_A), lb=np.array(rows_lb), ub=np.array(rows_ub))


def _extract_solution(
    pattern: str,
    roles: list[Role],
    employees: list[Employee],
    sol: np.ndarray,
    c_obj: np.ndarray,
    x_idx: dict,
    y_idx: dict,
    h_idx: dict,
) -> RosterOptimizationResult:
    """Step 3: Convert binary/integer MILP output vector into RosterOptimizationResult."""
    role_names = [r.name for r in roles]
    assignments = []
    ot_count, ot_cost = 0, 0.0

    for e, emp in enumerate(employees):
        chosen_d = next(d for d in range(7) if sol[x_idx[(e, d)]] == 1)
        reg_sched = {DAY_NAMES[day]: pattern[(day - chosen_d) % 7] for day in range(7)}

        ot_info = None
        for (ee, d, slot_idx, r_idx), v in y_idx.items():
            if ee == e and d == chosen_d and sol[v] == 1:
                day, shift = SLOTS[slot_idx]
                ot_info = (DAY_NAMES[day], shift, role_names[r_idx])
                ot_count += 1
                ot_cost += float(c_obj[v])
                break

        assignments.append(EmployeeAssignment(emp, chosen_d, reg_sched, ot_info))

    new_hires, hire_cost = {}, 0.0
    if h_idx:
        for r_idx, role in enumerate(roles):
            counts = {d: int(sol[h_idx[(r_idx, d)]]) for d in range(7) if sol[h_idx[(r_idx, d)]] > 0}
            if counts:
                new_hires[role.name] = counts
                hire_cost += sum(counts.values()) * role.salary

    total_add = ot_cost + hire_cost
    status = "SATISFIED_AS_IS" if total_add < 1e-6 else "ADJUSTMENT_REQUIRED"

    return RosterOptimizationResult(
        pattern=pattern,
        status=status,
        assignments=assignments,
        new_hires=new_hires,
        overtime_count=ot_count,
        overtime_monthly_cost=ot_cost,
        new_hires_monthly_cost=hire_cost,
        total_additional_monthly_cost=total_add,
    )


def solve_roster_for_pattern(
    pattern: str,
    roles: list[Role],
    employees: list[Employee],
    options: StaffingOptions,
    allow_adjustments: bool = True,
) -> RosterOptimizationResult | None:
    """Orchestrator: validates pattern, builds MILP model, solves, and extracts roster."""
    errors = check_pattern(pattern)
    if errors:
        raise ValueError("Invalid pattern: " + " ".join(errors))

    x_idx, y_idx, h_idx, c_obj, bounds, integrality = _build_decision_variables(
        pattern, roles, employees, options, allow_adjustments
    )
    constraints = _build_constraints(
        pattern, roles, employees, options, x_idx, y_idx, h_idx, len(c_obj)
    )

    res = milp(c=c_obj, constraints=constraints, integrality=integrality, bounds=bounds)
    if not res.success:
        return None

    return _extract_solution(
        pattern, roles, employees, np.round(res.x).astype(int), c_obj, x_idx, y_idx, h_idx
    )

def optimize_roster(
    roles: list[Role],
    employees: list[Employee],
    current_counts: dict[str, int],
    options: StaffingOptions,
    imposed_pattern: str | None = None,
) -> RosterOptimizationResult:
    """
    1. If imposed_pattern is provided: checks if current staff suffices, otherwise finds cheapest OT/hire mix.
    2. Otherwise: scans all 252 valid patterns for a $0-extra-cost fit first, then finds the best OT/hire trade-off.
    """
    if imposed_pattern is not None:
        direct = solve_roster_for_pattern(imposed_pattern, roles, employees, options, allow_adjustments=False)
        if direct is not None:
            return direct
        return solve_roster_for_pattern(imposed_pattern, roles, employees, options, allow_adjustments=True)

    patterns = admissible_patterns()
    availability = options.availability()

    # Step 1: Check if current staff can satisfy at least one pattern with $0 extra cost
    if all(2 * current_counts[r.name] >= 7 * int(np.ceil(r.required / availability)) for r in roles):
        for pattern in patterns:
            direct = solve_roster_for_pattern(pattern, roles, employees, options, allow_adjustments=False)
            if direct is not None:
                return direct

    # Step 2: Find cheapest Overtime vs. New Hire trade-off (prioritizing patterns without overtime deadlocks)
    non_blocked = [p for p in patterns if not has_structural_overtime_deadlock(p, roles, current_counts, options)]
    blocked = [p for p in patterns if has_structural_overtime_deadlock(p, roles, current_counts, options)]

    best_result: RosterOptimizationResult | None = None
    best_has_hires = True

    for pattern in non_blocked + blocked:
        if best_result is not None and not best_has_hires and pattern in blocked:
            break

        res = solve_roster_for_pattern(pattern, roles, employees, options, allow_adjustments=True)
        if res is not None:
            if best_result is None or res.total_additional_monthly_cost < best_result.total_additional_monthly_cost - 1e-6:
                best_result = res
                best_has_hires = len(res.new_hires) > 0

    return best_result

