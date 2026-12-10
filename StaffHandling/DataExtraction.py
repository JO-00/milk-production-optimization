# =============================================================================
# COUCHE  : EXTRACTION EXCEL -> DATACLASSES
# =============================================================================
from Models import*
import pandas as pd
from pathlib import Path
def load_staffing_from_excel(filepath: str | Path) -> tuple[list[Role], list[Employee], dict[str, int]]:
    """
    Lit les feuilles 'Roles' et 'Employees' d'un fichier Excel.
    Retourne (roles, employees, current_counts).
    """
    excel_file = pd.ExcelFile(filepath, engine="openpyxl")

    df_roles = pd.read_excel(excel_file, sheet_name="Roles")
    roles: list[Role] = []
    for _, row in df_roles.iterrows():
        raw_cover = "" if pd.isna(row.get("can_cover")) else str(row["can_cover"]).strip()
        can_cover_list = [r.strip() for r in raw_cover.split(",") if r.strip()]
        roles.append(
            Role(
                name=str(row["role"]).strip(),
                required=int(row["required"]),
                salary=float(row["salary"]),
                can_cover=can_cover_list,
            )
        )

    valid_roles = {r.name for r in roles}
    df_emp = pd.read_excel(excel_file, sheet_name="Employees")
    employees: list[Employee] = []
    current_counts: dict[str, int] = {r.name: 0 for r in roles}

    for _, row in df_emp.iterrows():
        role_name = str(row["role"]).strip()
        if role_name not in valid_roles:
            raise ValueError(f"Rôle inconnu '{role_name}' pour {row['first_name']} {row['last_name']}.")

        can_ot = True if "can_overtime" not in df_emp.columns or pd.isna(row["can_overtime"]) else bool(row["can_overtime"])
        employees.append(
            Employee(
                id=str(row["id"]).strip(),
                first_name=str(row["first_name"]).strip(),
                last_name=str(row["last_name"]).strip(),
                role=role_name,
                salary=float(row["salary"]),
                can_overtime=can_ot,
            )
        )
        current_counts[role_name] += 1

    return roles, employees, current_counts