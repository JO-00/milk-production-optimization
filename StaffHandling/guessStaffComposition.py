"""
Staffing - how many employees of each role does a 24h factory need?

INPUTS (per role): required members per shift, salary (and the roles it can also do, not used yet).
FIXED RULES (hardcoded): shifts A/B/C each day; a week has exactly 2A, 2B, 2C and 1 rest day.
OPTIONS: absence rate, personal holidays per week (role substitution is not implemented yet).

OBJECTIVE 1  solve_for_pattern(...)  : minimum cost for ONE given weekly pattern (e.g. AABBCCR)
OBJECTIVE 2  best_pattern(...)       : calls objective 1 for every admissible pattern, keeps the cheapest

Dependencies: pip install numpy scipy
"""

from StaffHandling.Models import*
from itertools import permutations

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp


SLOTS = [(day, shift) for day in range(7) for shift in SHIFTS]    # the 21 slots (day, shift)



# Common rule kept from the first version: no shift A on the day after a shift C.
# Set to False to accept all 630 arrangements of AABBCCR instead of 252.
FORBID_A_AFTER_C = True




# =============================================================================
# PATTERNS (fixed rules)
# =============================================================================

def days_with_c_followed_by_a(pattern: str) -> list[int]:
    """Days on which a shift C is followed by a shift A the next day (Sunday is followed by Monday).
    Shared by the pattern generator and the pattern checker."""
    return [day for day in range(7) if pattern[day] == "C" and pattern[(day + 1) % 7] == "A"]


def admissible_patterns() -> list[str]:
    """All weeks with exactly 2A, 2B, 2C and 1 rest day (630), minus those breaking
    the 'no A after C' rule if it is active."""
    patterns = sorted({"".join(arrangement) for arrangement in permutations("AABBCCR")})
    if FORBID_A_AFTER_C:
        patterns = [pattern for pattern in patterns if not days_with_c_followed_by_a(pattern)]
    return patterns


def check_pattern(pattern: str) -> list[str]:
    """List of the rules the pattern breaks (an empty list means the pattern is valid)."""
    errors = []

    if len(pattern) != 7 or any(symbol not in "ABCR" for symbol in pattern):
        return ["The pattern must have 7 symbols among A, B, C, R."]

    for shift in "ABC":
        if pattern.count(shift) != 2:
            errors.append(f"Equity rule: shift {shift} appears {pattern.count(shift)} times (must be 2).")

    if pattern.count("R") != 1:
        errors.append(f"There must be exactly 1 rest day (found {pattern.count('R')}).")

    if FORBID_A_AFTER_C:
        for day in days_with_c_followed_by_a(pattern):
            errors.append(f"Shift C on {DAY_NAMES[day]} followed by shift A on {DAY_NAMES[(day + 1) % 7]}.")
    return errors


def coverage_matrix(pattern: str) -> np.ndarray:
    """coverage[slot][start_day] = 1 if an employee who starts the pattern on weekday start_day
    works that slot = (day, shift)."""
    # shifted_patterns[start_day] = what an employee who starts on start_day does on each weekday
    shifted_patterns = [[pattern[(day - start_day) % 7] for day in range(7)] for start_day in range(7)]

    # For each of the 21 slots of the week, tell which start days have someone working in that slot.
    return np.array([[1.0 if shifted_pattern[day] == shift else 0.0 for shifted_pattern in shifted_patterns]
                     for day, shift in SLOTS])


# =============================================================================
# OBJECTIVE 1: minimum cost for one given pattern
# =============================================================================
def solve_role(role: Role, coverage_rows: np.ndarray, availability: float) -> list[int]:
    """Smallest-cost team for ONE role.
    Returns how many employees of this role start the pattern on each weekday (7 whole numbers)."""
    # People to schedule in each row so that enough of them are really present.
    people_to_schedule = role.required / availability

    result = milp(
        c=np.full(7, role.salary),                   # cost: salary for each employee
        constraints=LinearConstraint(coverage_rows,
                                     lb=np.full(len(coverage_rows), people_to_schedule),
                                     ub=np.inf),
        integrality=np.ones(7),                      # whole numbers of employees
        bounds=Bounds(0, np.inf),
    )
    if not result.success:
        raise RuntimeError(result.message)
    return [int(round(n_employees)) for n_employees in result.x]


def solve_for_pattern(pattern: str, roles: list[Role], options: Options) -> Solution:
    """Objective 1: for a given weekly pattern, the number of employees needed for each role."""
    errors = check_pattern(pattern)
    if errors:
        raise ValueError("Invalid pattern: " + " ".join(errors))

    availability = options.availability()
    # The 21 slots give only 7 different rows (each one appears 3 times): keep one copy of each.
    coverage_rows = np.unique(coverage_matrix(pattern), axis=0)

    starts = {role.name: solve_role(role, coverage_rows, availability) for role in roles}
    headcount = {role_name: sum(employees_per_day) for role_name, employees_per_day in starts.items()}
    total_cost = sum(headcount[role.name] * role.salary for role in roles)
    return Solution(pattern, headcount, starts, total_cost)


# =============================================================================
# OBJECTIVE 2: best pattern among all admissible ones
# =============================================================================
def best_pattern(roles: list[Role], options: Options) -> tuple[Solution, list[Solution]]:
    """Runs objective 1 for every admissible pattern. Returns (first cheapest solution, all cheapest ones)."""
    solutions = [solve_for_pattern(pattern, roles, options) for pattern in admissible_patterns()]
    lowest_cost = min(solution.cost for solution in solutions)
    cheapest_solutions = [solution for solution in solutions if abs(solution.cost - lowest_cost) < 1e-6]
    return cheapest_solutions[0], cheapest_solutions


# =============================================================================
# DISPLAY
# =============================================================================

def print_solution(solution: Solution, roles: list[Role]) -> None:
    print(f"Pattern {solution.pattern}")
    for role in roles:
        start_days_text = ", ".join(f"{n_employees} on {DAY_NAMES[start_day][:3]}"
                                    for start_day, n_employees in enumerate(solution.starts[role.name])
                                    if n_employees)
        print(f"  {role.name:<26}{solution.headcount[role.name]:>4} employees   (starting: {start_days_text})")
    print(f"  TOTAL: {sum(solution.headcount.values())} employees, monthly cost {solution.cost:,.0f}\n")


if __name__ == "__main__":
    ROLES = [
        Role("Agrifood engineer",      required=1,  salary=4500),
        Role("Maintenance engineer",   required=1,  salary=4500),
        Role("Maintenance technician", required=5,  salary=2200),
        Role("Lab technician",         required=4,  salary=2000),
        Role("Quality control",        required=2,  salary=1900),
        Role("Worker",                 required=10, salary=1200),
    ]
    PATTERN = "AABBCCR"

    print("=== OBJECTIVE 1: given pattern, no options ===")
    print_solution(solve_for_pattern(PATTERN, ROLES, Options()), ROLES)

    print("=== OBJECTIVE 1: absence 8 % + 1 holiday day per week ===")
    options_with_absence = Options(use_absence=True, absence_rate=0.08, use_holidays=True, holidays_per_week=1)
    print(f"(availability factor = {options_with_absence.availability():.3f})")
    print_solution(solve_for_pattern(PATTERN, ROLES, options_with_absence), ROLES)

    print("=== OBJECTIVE 2: best pattern among all admissible ones (no options) ===")
    best_solution, tied_solutions = best_pattern(ROLES, Options())
    print(f"{len(admissible_patterns())} admissible patterns tested; {len(tied_solutions)} reach the minimum cost.")
    print_solution(best_solution, ROLES)