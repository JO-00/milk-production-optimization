"""Construction du modèle Gurobi (fonction pure : pas de lecture de fichier, pas d'affichage).

Programmation linéaire multi-période :

    min  Σ_t p_t·g_t + M·Σ_t sh_t

    s.c. su_t + g_t + u_t − c_t + sh_t = d_t      ∀t  (besoin couvert)
         b_t = b_(t−1) + η·c_t − u_t / η          ∀t  (évolution batterie)
         b_t ≤ B                                  ∀t  (capacité batterie)
         c_t ≤ Cmax,  u_t ≤ Cmax                  ∀t  (vitesse charge / décharge)
         g_t ≤ Gmax                               ∀t  (contrat réseau, optionnel)
         su_t ≤ S_t                               ∀t  (solaire disponible)
         b_T ≥ b_0                                    (batterie rendue au moins aussi pleine)
         toutes les variables ≥ 0
"""
import gurobipy as gp
from gurobipy import GRB

from .schema import EnergyInput

# Toute petite pénalité sur charge + décharge : évite que le solveur charge et
# décharge la batterie en même temps (solution équivalente mais illisible).
EPS_CYCLE = 1e-4


def build_model(inp: EnergyInput):
    """Construit le modèle. Renvoie (modèle, variables, contraintes)."""
    H = inp.hours
    T = range(len(H))
    bat = inp.battery
    eta = bat.efficiency
    M = inp.params.shortage_penalty
    gmax = inp.params.grid_max_kwh

    m = gp.Model("energy")
    m.Params.OutputFlag = 0

    # ---- Variables ----
    su = m.addVars(T, lb=0, ub=[h.solar_kwh for h in H], name="solar_used")
    g = m.addVars(T, lb=0, name="grid")
    c = m.addVars(T, lb=0, name="charge")
    u = m.addVars(T, lb=0, name="discharge")
    b = m.addVars(T, lb=0, name="battery")
    sh = m.addVars(T, lb=0, name="shortage")

    # ---- Objectif ----
    m.setObjective(
        gp.quicksum(H[t].grid_price * g[t] for t in T)
        + M * sh.sum()
        + EPS_CYCLE * (c.sum() + u.sum()),
        GRB.MINIMIZE,
    )

    # ---- Contraintes ----
    cons = {}
    cons["demand"] = m.addConstrs(
        (su[t] + g[t] + u[t] - c[t] + sh[t] == H[t].demand_kwh for t in T), name="demand")

    def prev(t):
        return bat.initial_kwh if t == 0 else b[t - 1]

    cons["soc"] = m.addConstrs(
        (b[t] == prev(t) + eta * c[t] - (1 / eta) * u[t] for t in T), name="soc")
    cons["capacity"] = m.addConstrs((b[t] <= bat.capacity_kwh for t in T), name="capacity")
    cons["rate_charge"] = m.addConstrs((c[t] <= bat.max_rate_kwh for t in T), name="rate_c")
    cons["rate_discharge"] = m.addConstrs((u[t] <= bat.max_rate_kwh for t in T), name="rate_u")
    cons["end"] = m.addConstr(b[len(H) - 1] >= bat.initial_kwh, name="end_level")
    if gmax is not None:
        cons["grid"] = m.addConstrs((g[t] <= gmax for t in T), name="grid_max")

    variables = {"solar_used": su, "grid": g, "charge": c, "discharge": u,
                 "battery": b, "shortage": sh}
    return m, variables, cons
