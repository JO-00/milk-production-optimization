import io
import pandas as pd
import streamlit as st

from StaffHandling.DataExtraction import load_staffing_from_excel
from guessStaffComposition import*
from StaffHandling.Adjust_Staff_Comosition import optimize_roster

# Import your existing engine (adjust the filename if yours is named differently, e.g. objectif3)


st.set_page_config(page_title="24/7 Factory Staffing & Roster Optimizer", layout="wide")
st.title("24/7 Factory Workforce & Shift Optimization")

# =============================================================================
# SIDEBAR: GLOBAL PARAMETERS & OPTIONS
# =============================================================================
with st.sidebar:
    st.header("Global Parameters")
    use_absence = st.checkbox("Account for absence rate", value=False)
    absence_rate = st.slider("Absence rate (%)", 0, 30, 8, disabled=not use_absence) / 100.0

    use_holidays = st.checkbox("Account for personal holidays", value=False)
    holidays_per_week = st.slider("Holidays / week (days)", 0.0, 2.0, 1.0, 0.5, disabled=not use_holidays)

    st.divider()
    st.subheader("Roster & Overtime Rules (Obj 3)")
    allow_substitution = st.checkbox("Allow cross-role substitution (can_cover)", value=True)
    overtime_multiplier = st.number_input("Overtime pay multiplier", min_value=1.0, max_value=3.0, value=1.5, step=0.1)

    base_options = StaffingOptions(
        allow_substitution=allow_substitution,
        overtime_multiplier=overtime_multiplier,
        use_absence=use_absence,
        absence_rate=absence_rate,
        use_holidays=use_holidays,
        holidays_per_week=holidays_per_week,
    )
    st.info(f"Effective Availability Factor: **{base_options.availability():.1%}**")


# =============================================================================
# HELPER: BUILD SAMPLE EXCEL TEMPLATE IN MEMORY
# =============================================================================
def generate_excel_template() -> bytes:
    df_roles = pd.DataFrame([
        {"role": "Agrifood engineer",      "required": 1,  "salary": 4500, "can_cover": "Lab technician, Quality control"},
        {"role": "Maintenance engineer",   "required": 1,  "salary": 4500, "can_cover": "Maintenance technician"},
        {"role": "Maintenance technician", "required": 2,  "salary": 2200, "can_cover": ""},
        {"role": "Lab technician",         "required": 1,  "salary": 2000, "can_cover": ""},
    ])
    df_emp = pd.DataFrame([
        {"id": "E01", "first_name": "Ali",     "last_name": "Ben Salah", "role": "Agrifood engineer",      "salary": 4500, "can_overtime": True},
        {"id": "E02", "first_name": "Sami",    "last_name": "Trabelsi",  "role": "Agrifood engineer",      "salary": 4600, "can_overtime": True},
        {"id": "E03", "first_name": "Nadia",   "last_name": "Khelifi",   "role": "Agrifood engineer",      "salary": 4500, "can_overtime": True},
        {"id": "E04", "first_name": "Mouna",   "last_name": "Jaziri",    "role": "Agrifood engineer",      "salary": 4550, "can_overtime": True},
        {"id": "M01", "first_name": "Hedi",    "last_name": "Gharbi",    "role": "Maintenance engineer",   "salary": 4500, "can_overtime": True},
        {"id": "M02", "first_name": "Tarek",   "last_name": "Zouari",    "role": "Maintenance engineer",   "salary": 4500, "can_overtime": True},
        {"id": "M03", "first_name": "Salma",   "last_name": "Ayari",     "role": "Maintenance engineer",   "salary": 4600, "can_overtime": True},
        {"id": "T01", "first_name": "Karim",   "last_name": "Mansour",   "role": "Maintenance technician", "salary": 2200, "can_overtime": True},
        {"id": "T02", "first_name": "Youssef", "last_name": "Chaabane",  "role": "Maintenance technician", "salary": 2250, "can_overtime": True},
        {"id": "T03", "first_name": "Amine",   "last_name": "Dridi",     "role": "Maintenance technician", "salary": 2150, "can_overtime": True},
        {"id": "T04", "first_name": "Malek",   "last_name": "Baccouche", "role": "Maintenance technician", "salary": 2200, "can_overtime": True},
        {"id": "T05", "first_name": "Rami",    "last_name": "Haddad",    "role": "Maintenance technician", "salary": 2300, "can_overtime": True},
        {"id": "T06", "first_name": "Walid",   "last_name": "Kammoun",   "role": "Maintenance technician", "salary": 2200, "can_overtime": True},
        {"id": "L01", "first_name": "Ines",    "last_name": "Mrad",      "role": "Lab technician",         "salary": 2000, "can_overtime": True},
        {"id": "L02", "first_name": "Sarra",   "last_name": "Feki",      "salary": 2050, "role": "Lab technician",         "can_overtime": True},
        {"id": "L03", "first_name": "Bilel",   "last_name": "Oueslati",  "role": "Lab technician",         "salary": 2000, "can_overtime": True},
        {"id": "L04", "first_name": "Meriem",  "last_name": "Bouaziz",   "role": "Lab technician",         "salary": 2000, "can_overtime": True},
    ])
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df_roles.to_excel(writer, sheet_name="Roles", index=False)
        df_emp.to_excel(writer, sheet_name="Employees", index=False)
    return buf.getvalue()


def render_capacity_solution(sol, roles: list[Role]):
    col1, col2, col3 = st.columns(3)
    col1.metric("Selected Pattern", sol.pattern)
    col2.metric("Total Headcount", f"{sum(sol.headcount.values())} employees")
    col3.metric("Monthly Payroll Cost", f"{sol.cost:,.0f}")

    rows = []
    for r in roles:
        starts = sol.starts[r.name]
        row = {
            "Role": r.name,
            "Required / Shift": r.required,
            "Total Needed": sol.headcount[r.name],
            "Monthly Cost": sol.headcount[r.name] * r.salary,
        }
        for d_idx, day in enumerate(DAY_NAMES):
            row[day[:3]] = starts[d_idx]
        rows.append(row)

    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)


# =============================================================================
# SHARED ROLE EDITOR FOR OBJECTIVES 1 & 2
# =============================================================================
DEFAULT_ROLES_DF = pd.DataFrame([
    {"Role": "Agrifood engineer",      "Required per Shift": 1,  "Monthly Salary": 4500.0},
    {"Role": "Maintenance engineer",   "Required per Shift": 1,  "Monthly Salary": 4500.0},
    {"Role": "Maintenance technician", "Required per Shift": 5,  "Monthly Salary": 2200.0},
    {"Role": "Lab technician",         "Required per Shift": 4,  "Monthly Salary": 2000.0},
    {"Role": "Quality control",        "Required per Shift": 2,  "Monthly Salary": 1900.0},
    {"Role": "Worker",                 "Required per Shift": 10, "Monthly Salary": 1200.0},
])

tab1, tab2, tab3 = st.tabs([
    "Objective 1: Given Pattern -> Headcount",
    "Objective 2: Find Best Pattern",
    "Objective 3: Evaluate Excel Roster (OT vs Hire)",
])

# -----------------------------------------------------------------------------
# TAB 1: OBJECTIVE 1
# -----------------------------------------------------------------------------
with tab1:
    st.subheader("Minimum Staffing for a Specific Pattern")
    col_pat, col_info = st.columns([1, 2])
    valid_pats = admissible_patterns()
    with col_pat:
        chosen_pattern = st.selectbox("Select or type a 7-day pattern", options=valid_pats, index=valid_pats.index("AABBCCR") if "AABBCCR" in valid_pats else 0)
    with col_info:
        st.caption(f"{len(valid_pats)} admissible patterns available (2A, 2B, 2C, 1R, no A after C).")

    edited_roles_1 = st.data_editor(DEFAULT_ROLES_DF, num_rows="dynamic", key="roles_obj1", use_container_width=True)

    if st.button("Calculate Staffing (Objective 1)", type="primary"):
        roles_obj1 = [
            Role(name=str(row["Role"]), required=int(row["Required per Shift"]), salary=float(row["Monthly Salary"]))
            for _, row in edited_roles_1.dropna().iterrows()
        ]
        try:
            sol1 = solve_for_pattern(chosen_pattern, roles_obj1, base_options)
            render_capacity_solution(sol1, roles_obj1)
        except Exception as e:
            st.error(str(e))

# -----------------------------------------------------------------------------
# TAB 2: OBJECTIVE 2
# -----------------------------------------------------------------------------
with tab2:
    st.subheader("Find the Cheapest Pattern Across All Valid Rotations")
    edited_roles_2 = st.data_editor(DEFAULT_ROLES_DF, num_rows="dynamic", key="roles_obj2", use_container_width=True)

    if st.button("Find Best Pattern (Objective 2)", type="primary"):
        roles_obj2 = [
            Role(name=str(row["Role"]), required=int(row["Required per Shift"]), salary=float(row["Monthly Salary"]))
            for _, row in edited_roles_2.dropna().iterrows()
        ]
        with st.spinner(f"Testing all {len(admissible_patterns())} admissible patterns..."):
            best_sol, tied_sols = best_pattern(roles_obj2, base_options)
        st.success(f"Tested {len(admissible_patterns())} patterns — **{len(tied_sols)}** achieve the minimum cost.")
        render_capacity_solution(best_sol, roles_obj2)
        if len(tied_sols) > 1:
            with st.expander("View all tied optimal patterns"):
                st.write(", ".join(s.pattern for s in tied_sols))

# -----------------------------------------------------------------------------
# TAB 3: OBJECTIVE 3 (EXCEL ROSTER)
# -----------------------------------------------------------------------------
with tab3:
    st.subheader("Evaluate Current Employees from Excel (Overtime vs. New Hires)")

    col_up, col_dl = st.columns([2, 1])
    with col_dl:
        st.download_button(
            label="Download Sample Excel Template",
            data=generate_excel_template(),
            file_name="factory_roster_template.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    with col_up:
        uploaded_file = st.file_uploader("Upload Excel file (.xlsx with 'Roles' and 'Employees' sheets)", type=["xlsx"])

    pattern_mode = st.radio(
        "Pattern selection mode",
        ["Auto-find best pattern for my current team", "Test against one specific imposed pattern"],
        horizontal=True,
    )
    imposed_pat = None
    if pattern_mode == "Test against one specific imposed pattern":
        imposed_pat = st.selectbox("Imposed pattern", options=admissible_patterns(), key="imposed_obj3")

    if uploaded_file is not None:
        try:
            roles_3, employees_3, current_counts = load_staffing_from_excel(uploaded_file)

            with st.expander("Preview Loaded Excel Data", expanded=False):
                c_r, c_e = st.columns(2)
                c_r.write("**Roles & Current Headcount**")
                c_r.dataframe(
                    pd.DataFrame([
                        {"Role": r.name, "Required/Shift": r.required, "Current Staff": current_counts[r.name], "Salary": r.salary, "Can Cover": ", ".join(r.can_cover)}
                        for r in roles_3
                    ]),
                    hide_index=True,
                    use_container_width=True,
                )
                c_e.write(f"**Employees ({len(employees_3)} total)**")
                c_e.dataframe(
                    pd.DataFrame([vars(e) for e in employees_3]),
                    hide_index=True,
                    use_container_width=True,
                )

            if st.button("Optimize Roster (Objective 3)", type="primary"):
                with st.spinner("Running MILP roster optimization..."):
                    res3 = optimize_roster(
                        roles=roles_3,
                        employees=employees_3,
                        current_counts=current_counts,
                        options=base_options,
                        imposed_pattern=imposed_pat,
                    )

                if res3 is None:
                    st.error("No feasible solution found.")
                else:
                    # Top KPI summary
                    m1, m2, m3, m4 = st.columns(4)
                    m1.metric("Chosen Pattern", res3.pattern)
                    m2.metric("Status", "Satisfied As-Is" if res3.status == "SATISFIED_AS_IS" else "Adjustments Needed")
                    m3.metric("Overtime Shifts / Wk", f"{res3.overtime_count} ({res3.overtime_monthly_cost:,.0f}/mo)")
                    m4.metric("Extra Monthly Cost", f"{res3.total_additional_monthly_cost:,.0f}")

                    if res3.status == "SATISFIED_AS_IS":
                        st.success("Your current employees satisfy this pattern with ZERO overtime and ZERO new hires.")
                    else:
                        if res3.new_hires:
                            st.warning("**Recommended New Hires:**")
                            hire_rows = []
                            for role_name, day_map in res3.new_hires.items():
                                for d_idx, cnt in day_map.items():
                                    hire_rows.append({"Role": role_name, "Start Day": DAY_NAMES[d_idx], "Count": cnt})
                            st.dataframe(pd.DataFrame(hire_rows), hide_index=True)

                    # Full Weekly Schedule Table
                    st.markdown("### Individual Weekly Roster & Overtime Assignments")
                    sched_rows = []
                    for a in res3.assignments:
                        row = {
                            "ID": a.employee.id,
                            "Name": f"{a.employee.first_name} {a.employee.last_name}",
                            "Role": a.employee.role,
                            "Start Day": DAY_NAMES[a.start_day][:3],
                        }
                        for day in DAY_NAMES:
                            cell = a.regular_schedule[day]
                            if a.overtime_shift and a.overtime_shift[0] == day:
                                _, ot_sh, ot_role = a.overtime_shift
                                suffix = f" ({ot_role})" if ot_role != a.employee.role else ""
                                cell = f"R + OT:{ot_sh}{suffix}"
                            row[day[:3]] = cell
                        sched_rows.append(row)

                    st.dataframe(pd.DataFrame(sched_rows), hide_index=True, use_container_width=True)

        except Exception as e:
            st.error(f"Error reading or solving Excel file: {e}")
    else:
        st.info("Download the sample Excel template above or upload your own `.xlsx` file to test Objective 3.")