# 24/7 Factory Workforce & Shift Optimization

A Streamlit-based operations research application designed to optimize shift rotations, calculate minimum headcounts, and generate individual employee rosters (balancing overtime vs. new hires) for continuous 24/7 factory operations.

---

## Global Parameters (Sidebar)

Before running any of the three core modules, configure the baseline operational rules in the left sidebar:

* **Absence Rate (`0%` – `30%`):** Accounts for unplanned absenteeism by scaling up required staffing capacity.
* **Personal Holidays (`0.0` – `2.0` days/week):** Accounts for planned time off per employee per week.
* **Effective Availability Factor:** Automatically calculated percentage reflecting net available workforce capacity after absences and holidays.
* **Cross-Role Substitution (`can_cover`):** *(Objective 3 only)* Allows higher-skilled or multi-skilled staff to cover shifts for other designated roles.
* **Overtime Pay Multiplier (`1.0x` – `3.0x`):** *(Objective 3 only)* Sets the cost multiplier applied when an employee works an overtime shift on their rest day (`R`).

---

## Core Functionalities

### 1. Objective 1: Given Pattern $\rightarrow$ Headcount
Calculates the exact minimum number of employees required per role and their staggered start days when following a **specific, pre-selected 7-day shift rotation**.

* **What it needs (Inputs):**
  * **7-Day Shift Pattern:** Selected from admissible rotations (must contain 2 Morning shifts `A`, 2 Afternoon shifts `B`, 2 Night shifts `C`, and 1 Rest day `R`, with no Morning shift `A` immediately following a Night shift `C`).
  * **Role Requirements Table:** Editable table specifying each `Role`, `Required per Shift` (headcount needed on every shift), and `Monthly Salary`.
* **What it gives (Outputs):**
  * **KPI Summary:** Selected pattern, total factory headcount, and total monthly payroll cost.
  * **Staffing Breakdown Table:** Shows per-role headcount needed, monthly cost per role, and the exact number of employees starting their rotation on each day of the week (`Mon` through `Sun`).

---

### 2. Objective 2: Find Best Pattern
Evaluates **all admissible 7-day shift patterns** to discover which rotation minimizes total headcount and monthly payroll cost for your factory's role structure.

* **What it needs (Inputs):**
  * **Role Requirements Table:** Editable table specifying each `Role`, `Required per Shift`, and `Monthly Salary`.
* **What it gives (Outputs):**
  * **Optimization Summary:** Total number of valid patterns tested and how many patterns tie for the lowest cost.
  * **Optimal Capacity Solution:** The winning pattern, minimum total headcount, lowest possible monthly payroll cost, and staggered daily start counts per role.
  * **Tied Optimal Patterns List:** An expandable list displaying all alternative shift patterns that achieve the exact same minimum cost.

---

### 3. Objective 3: Evaluate Excel Roster (Overtime vs. New Hires)
Audits your **existing workforce** against operational demands using Mixed-Integer Linear Programming (MILP) to determine if current staff can cover the schedule, or if overtime and/or new hires are required at minimum extra cost.

* **What it needs (Inputs):**
  * **Excel Workbook (`.xlsx`):** Must contain two sheets (a downloadable sample template is built into the app):
    1. `Roles`: Columns `role`, `required` (per shift), `salary`, and `can_cover` (comma-separated list of secondary roles this role can substitute for).
    2. `Employees`: Columns `id`, `first_name`, `last_name`, `role`, `salary`, and `can_overtime` (`True`/`False`).
  * **Pattern Selection Mode:**
    * *Auto-find best pattern:* Lets the optimizer choose the rotation that best fits your current team.
    * *Imposed pattern:* Forces the roster evaluation against one specific 7-day pattern.
* **What it gives (Outputs):**
  * **KPI Summary:** Chosen pattern, feasibility status (`Satisfied As-Is` vs. `Adjustments Needed`), weekly overtime shift count & monthly overtime cost, and total extra monthly cost.
  * **New Hire Recommendations:** If current staff + overtime cannot cover demand, outputs a table specifying the exact `Role`, `Start Day`, and `Count` of new employees to hire.
  * **Individual Weekly Roster:** A day-by-day (`Mon`–`Sun`) schedule for every employee showing their assigned `Start Day`, regular shifts (`A`, `B`, `C`), rest days (`R`), and any assigned overtime shifts (formatted as `R + OT:<Shift> (<Covered Role>)`).