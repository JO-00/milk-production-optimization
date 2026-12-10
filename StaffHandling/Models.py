from __future__ import annotations

from dataclasses import dataclass, field


SHIFTS = ["A", "B", "C"]
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
FORBID_A_AFTER_C = True

@dataclass
class Role:
    name: str
    required: int                                    # members required in EACH shift
    salary: float                                    # monthly salary
    can_cover: list[str] = field(default_factory=list)   # other roles this role can do (e.g. engineer -> technician)


@dataclass
class Options:
    allow_substitution: bool = False                 # a role may cover the roles in its can_cover list
    use_absence: bool = False
    absence_rate: float = 0.0                        # e.g. 0.08 = 8 % of employees absent on a given day
    use_holidays: bool = False
    holidays_per_week: float = 0.0  # personal holiday days per employee per week (out of 6 working days)

    def availability(self) -> float:
        """Average fraction of an employee's scheduled shifts that are actually worked."""
        availability = 1.0
        if self.use_absence:
            availability *= 1.0 - self.absence_rate
        if self.use_holidays:
            availability *= (6.0 - self.holidays_per_week) / 6.0
        return availability


@dataclass
class Solution:
    pattern: str
    headcount: dict[str, int]                        # role -> number of employees
    starts: dict[str, list[int]]                     # role -> employees starting on each weekday
    cost: float

@dataclass
class Employee:
    id: str
    first_name: str
    last_name: str
    role: str
    salary: float
    can_overtime: bool = True  # Droit à max 1 shift supplémentaire par semaine sur son jour R
@dataclass
class StaffingOptions(Options):
    overtime_multiplier: float = 1.5  # Majoration du shift supplémentaire (+50 %)
    weeks_per_month: float = 4.33     # 6 shifts/sem * 4.33 ≈ 26 shifts/mois


@dataclass
class EmployeeAssignment:
    employee: Employee
    start_day: int
    regular_schedule: dict[str, str]
    overtime_shift: tuple[str, str, str] | None  # (Jour_repos, Shift_couvert, Rôle_couvert)


@dataclass
class RosterOptimizationResult:
    pattern: str
    status: str  # "SATISFIED_AS_IS" ou "ADJUSTMENT_REQUIRED"
    assignments: list[EmployeeAssignment]
    new_hires: dict[str, dict[int, int]]
    overtime_count: int
    overtime_monthly_cost: float
    new_hires_monthly_cost: float
    total_additional_monthly_cost: float