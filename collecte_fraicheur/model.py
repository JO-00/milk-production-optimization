"""Construction du modèle Gurobi (fonction pure : pas de lecture de fichier, pas d'affichage).

Programmation linéaire mixte : tournées avec profits, fenêtres de temps, classes de fraîcheur,
deux tournées par camion.

    max  Σ_j Σ_c (π_c − p_j)·a_j·w_jc − Σ_ij c_ij·x_ij − h·(Σ_j s_j·y_j + δ·Σ_r z_r)
         − Σ_s F_s·Σ_j x_sj − λ·Σ_j a_j·(1 − y_j)

    s.c. Σ_i x_ij = Σ_k x_jk = y_j ,  Σ_i x_ir = Σ_k x_rk = z_r            (1) visites, passages au hub
         Σ_j x_sj ≤ m_s (camions au hub) ;  = 1 (camion en route)          (2) flotte
         u_j ≥ u_i + a_j − Q(1 − x_ij) ,  a_j·y_j ≤ u_j ≤ Q                (3) charge
         t_j ≥ t_i + s_i + τ_ij − M(1 − x_ij)                                (4) temps
         r_j·y_j ≤ t_j ≤ l_j                                                 (5) fenêtre
         e_j ≥ t_j + s_j + τ_j0 − M(1 − x_j0 − Σ_r x_jr) ,  e_i ≥ e_j − M(1 − x_ij) ,  e_j ≤ H   (6) arrivée au hub
         Σ_c w_jc = y_j ,  e_j − r_j ≤ U_c − μ + M(1 − w_jc)                 (7) classe de fraîcheur
         Σ_j a_j·y_j ≤ Σ_s (Q − L_s)·Σ_j x_sj + Q·Σ_r z_r                    (8) coupe de capacité
         b_j ≥ Σ_(i∈R∪S⁰) x_ij ,  b_j ≥ b_i + x_ij − 1 ,  Σ_r x_jr ≤ 1 − b_j  (9) deux tournées max

s : départ (camions vides au hub, ou camion en route) ; r : passage au hub pour vider la citerne ;
S⁰ : départs sans passage restant ; e_j − r_j : âge du lait de j à l'arrivée ; μ : marge de sécurité.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import gurobipy as gp
from gurobipy import GRB

from .graph import RoadGraph
from .schema import HUB_ID, CollectionInput

END = "END"   # le hub, vu comme point d'arrivée final des tournées


@dataclass
class Start:
    """Point de départ d'une (ou plusieurs) tournée(s)."""
    key: str
    node: str                    # HUB ou id de ferme (position actuelle du camion)
    time: float                  # heure à laquelle le camion peut repartir
    load: float = 0.0            # litres déjà à bord
    onboard: list = field(default_factory=list)   # [(ferme, litres, heure de fin de traite)]
    fixed_cost: float = 0.0      # F si le camion n'a pas encore roulé aujourd'hui
    count: int = 1               # nombre de camions identiques (groupe au hub)
    trucks: list = field(default_factory=list)    # numéros des camions représentés
    reloads: int = 1             # passages au hub encore permis (par camion)

    @property
    def must_return(self) -> bool:
        return self.node != HUB_ID or self.load > 0


@dataclass
class FarmTodo:
    litres: float
    ready: float
    latest: float | None = None
    purchase: float = 0.0


def set_limits(m, seconds: float) -> None:
    """Limite en unités de travail Gurobi (≈ secondes, déterministe), temps réel plafonné à 3×."""
    m.Params.WorkLimit = seconds
    m.Params.TimeLimit = 3 * seconds
    m.Params.MIPFocus = 1      # priorité aux bonnes solutions (mesuré : meilleur sur tous nos scénarios)


def static_starts(inp: CollectionInput) -> list[Start]:
    """Début de journée : tous les camions vides au hub."""
    k = inp.fleet.trucks
    if k == 0:
        return []
    return [Start(key="S0", node=HUB_ID, time=inp.hub.open_time, fixed_cost=inp.fleet.fixed_cost,
                  count=k, trucks=list(range(1, k + 1)), reloads=inp.fleet.max_trips - 1)]


def static_todo(inp: CollectionInput) -> dict[str, FarmTodo]:
    return {f.id: FarmTodo(f.litres, f.ready_time, f.latest_pickup, inp.purchase(f)) for f in inp.farms}


def build_model(inp: CollectionInput, g: RoadGraph, starts: list[Start], todo: dict[str, FarmTodo],
                factor: float = 1.0, objective: str | None = None, env=None):
    """Construit le modèle. Renvoie (modèle, variables, données utiles à la lecture)."""
    objective = objective or inp.solver.objective
    Q = inp.fleet.capacity_l
    H = inp.hub.close_time
    unload = inp.hub.unload_min / 60
    P = inp.prices
    classes = inp.freshness.planning_classes()   # seuils moins la marge de sécurité
    h_driver = inp.fleet.driver_per_hour
    N = list(todo)
    a = {j: todo[j].litres for j in N}
    r = {j: todo[j].ready for j in N}
    srv = {j: g.service_h(j, a[j]) for j in N}
    t_ub = {j: min(H, todo[j].latest if todo[j].latest is not None else H) for j in N}
    S = {s.key: s for s in starts}
    n_reload = sum(s.count * s.reloads for s in starts) if N else 0
    R = [f"R{k}" for k in range(1, n_reload + 1)]
    loc = {**{s.key: s.node for s in starts}, **{j: j for j in N}, **dict.fromkeys(R, HUB_ID), END: HUB_ID}

    def tau(i, j):
        return g.hours(loc[i], loc[j], factor)

    # ---------- Arcs (sans ceux qui ne peuvent pas servir) ----------
    arcs = []
    for s in starts:
        for j in N:
            if s.load + a[j] <= Q and s.time + tau(s.key, j) <= t_ub[j] \
                    and max(s.time + tau(s.key, j), r[j]) + srv[j] + tau(j, END) <= H:
                arcs.append((s.key, j))
        if s.must_return:
            arcs.append((s.key, END))
            if s.load > 0 and s.reloads > 0:
                arcs += [(s.key, q) for q in R]
    for (i, j) in sorted(g.farm_arcs):   # ordre fixe : résultats reproductibles
        if i in todo and j in todo and a[i] + a[j] <= Q and r[i] + srv[i] + tau(i, j) <= t_ub[j]:
            arcs.append((i, j))
    for j in N:
        arcs.append((j, END))
        arcs += [(j, q) for q in R] + [(q, j) for q in R]

    m = gp.Model("collecte_fraicheur", env=env)
    m.Params.OutputFlag = 0
    set_limits(m, inp.solver.time_limit)
    m.Params.MIPGap = inp.solver.mip_gap

    x = m.addVars(arcs, vtype=GRB.BINARY, name="x")
    y = m.addVars(N, vtype=GRB.BINARY, name="y")
    w = m.addVars([(j, c) for j in N for c, _ in classes], vtype=GRB.BINARY, name="w")
    z = m.addVars(R, vtype=GRB.BINARY, name="z")
    b = m.addVars(N, vtype=GRB.BINARY, name="b")     # 1 : ferme visitée pendant la dernière tournée du camion
    u = m.addVars(N, lb=0, ub=Q, name="u")
    t = m.addVars(N, lb=0, ub=t_ub, name="t")
    tr = m.addVars(R, lb=0, ub=H, name="t_hub")
    e = m.addVars(N, lb=0, ub=H, name="e")

    out_of = {n: [] for n in [*S, *N, *R]}
    into = {n: [] for n in [*N, *R, END]}
    for (i, j) in arcs:
        out_of[i].append(j)
        into[j].append(i)

    # (1) chaque ferme est visitée au plus une fois ; (1') passages au hub
    m.addConstrs((gp.quicksum(x[i, j] for i in into[j]) == y[j] for j in N), name="in")
    m.addConstrs((gp.quicksum(x[j, k] for k in out_of[j]) == y[j] for j in N), name="out")
    m.addConstrs((gp.quicksum(x[i, q] for i in into[q]) == z[q] for q in R), name="hub_in")
    m.addConstrs((gp.quicksum(x[q, k] for k in out_of[q]) == z[q] for q in R), name="hub_out")
    m.addConstrs((z[R[k]] >= z[R[k + 1]] for k in range(len(R) - 1)), name="sym")   # casse les symétries
    # (2) flotte
    for s in starts:
        lhs = gp.quicksum(x[s.key, j] for j in out_of[s.key])
        m.addConstr(lhs == 1 if s.must_return else lhs <= s.count, name=f"fleet_{s.key}")
    # (3) charge (citerne vide après un passage au hub)
    m.addConstrs((u[j] >= a[j] * y[j] for j in N), name="u_min")
    for (i, j) in arcs:
        if j in N and i in S:
            m.addConstr(u[j] >= S[i].load + a[j] - Q * (1 - x[i, j]), name=f"load_{i}_{j}")
        elif j in N and i in N:
            m.addConstr(u[j] >= u[i] + a[j] - Q * (1 - x[i, j]), name=f"load_{i}_{j}")
    # (4) temps (élimine aussi les sous-tours) et (5) fenêtres
    for (i, j) in arcs:
        if j == END:
            continue
        tj = t[j] if j in N else tr[j]
        if i in S:
            big = S[i].time + tau(i, j)
            m.addConstr(tj >= S[i].time + tau(i, j) - big * (1 - x[i, j]), name=f"time_{i}_{j}")
        elif i in N:
            big = t_ub[i] + srv[i] + tau(i, j)
            m.addConstr(tj >= t[i] + srv[i] + tau(i, j) - big * (1 - x[i, j]), name=f"time_{i}_{j}")
        else:   # i est un passage au hub
            big = H + unload + tau(i, j)
            m.addConstr(tj >= tr[i] + unload + tau(i, j) - big * (1 - x[i, j]), name=f"time_{i}_{j}")
    m.addConstrs((t[j] >= r[j] * y[j] for j in N), name="ready")
    # (6) arrivée au hub (retour final ou passage) : une seule contrainte par ferme
    for j in N:
        big = t_ub[j] + srv[j] + tau(j, END)
        to_hub = x[j, END] + gp.quicksum(x[j, q] for q in R)
        m.addConstr(e[j] >= t[j] + srv[j] + tau(j, END) - big * (1 - to_hub), name=f"ret_{j}")
    for (i, j) in arcs:
        if i in N and j in N:
            m.addConstr(e[i] >= e[j] - H * (1 - x[i, j]), name=f"retprop_{i}_{j}")
    # (7) classe de fraîcheur à l'arrivée : âge = e_j − r_j
    m.addConstrs((w.sum(j, "*") == y[j] for j in N), name="one_class")
    for j in N:
        for c, umax in classes:
            m.addConstr(e[j] - r[j] <= umax + max(0.0, H - r[j] - umax) * (1 - w[j, c]), name=f"cls_{j}_{c}")
    # Lait déjà à bord (simulation) : sa classe dépend de l'arrivée du camion au hub
    wb = {}
    all_cls = classes + [("P4", None)]
    for s in starts:
        if not s.onboard:
            continue
        ub = max(H, s.time + tau(s.key, END))
        es = m.addVar(lb=0, ub=ub, name=f"e_{s.key}")
        for j in out_of[s.key]:
            if j == END:
                big = s.time + tau(s.key, END)
                m.addConstr(es >= s.time + tau(s.key, END) - big * (1 - x[s.key, END]))
            elif j in N:
                m.addConstr(es >= e[j] - H * (1 - x[s.key, j]))
            else:
                m.addConstr(es >= tr[j] - H * (1 - x[s.key, j]))
        for bi, (_, _, ready) in enumerate(s.onboard):
            for c, _ in all_cls:
                wb[s.key, bi, c] = m.addVar(vtype=GRB.BINARY, name=f"wb_{s.key}_{bi}_{c}")
            m.addConstr(gp.quicksum(wb[s.key, bi, c] for c, _ in all_cls) == 1)
            for c, umax in classes:
                m.addConstr(es - ready <= umax + max(0.0, ub - ready - umax) * (1 - wb[s.key, bi, c]))
    # (9) deux tournées max par camion : après un passage au hub (b = 1), plus de passage
    for j in N:
        feeders = [i for i in into[j] if i in R or (i in S and S[i].reloads == 0)]
        if feeders:
            m.addConstr(b[j] >= gp.quicksum(x[i, j] for i in feeders), name=f"last_{j}")
        to_hub = [q for q in out_of[j] if q in R]
        if to_hub:
            m.addConstr(gp.quicksum(x[j, q] for q in to_hub) <= 1 - b[j], name=f"nohub_{j}")
    for (i, j) in arcs:
        if i in N and j in N:
            m.addConstr(b[j] >= b[i] + x[i, j] - 1, name=f"lastprop_{i}_{j}")
    # (8) coupe de capacité (resserre la relaxation)
    m.addConstr(gp.quicksum(a[j] * y[j] for j in N)
                <= gp.quicksum((Q - S[i].load) * x[i, j] for (i, j) in arcs if i in S and j in N)
                + Q * z.sum(), name="cap_cut")

    # ---------- Objectif ----------
    route_cost = gp.quicksum(g.arc_cost(loc[i], loc[j], factor) * x[i, j] for (i, j) in arcs) \
        + h_driver * (gp.quicksum(srv[j] * y[j] for j in N) + unload * z.sum())
    fixed = gp.quicksum(S[i].fixed_cost * x[i, j] for (i, j) in arcs if i in S and j in N)
    left = gp.quicksum(a[j] * (1 - y[j]) for j in N)
    if objective == "profit":
        value = gp.quicksum((P.value(c) - todo[j].purchase) * a[j] * w[j, c] for j in N for c, _ in classes) \
            + gp.quicksum(P.value(c) * S[s].onboard[bi][1] * v for (s, bi, c), v in wb.items())
        m.setObjective(value - route_cost - fixed - P.uncollected_penalty * left, GRB.MAXIMIZE)
    else:
        # Approche classique : d'abord le plus de litres, ensuite le moins de km
        m.ModelSense = GRB.MINIMIZE
        m.setObjectiveN(left, index=0, priority=2, name="litres_laisses")
        m.setObjectiveN(gp.quicksum(g.dist(loc[i], loc[j]) * x[i, j] for (i, j) in arcs),
                        index=1, priority=1, name="km")

    m.update()
    variables = {"x": x, "y": y, "w": w, "z": z, "u": u, "t": t, "e": e}
    data = {"arcs": arcs, "starts": S, "todo": todo, "factor": factor, "reloads": R}
    return m, variables, data
