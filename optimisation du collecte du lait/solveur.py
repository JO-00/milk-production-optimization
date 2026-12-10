"""
solveur.py : le modèle de tournées de collecte (CVRP, formulation MTZ) avec Gurobi.

Ce fichier ne connaît rien de FastAPI : il reçoit des dictionnaires Python
et renvoie un résultat. On peut donc le tester tout seul.
"""
import math
import time

import gurobipy as gp
from gurobipy import GRB


class ProblemeInfaisable(Exception):
    """Levée quand aucune tournée ne respecte les contraintes (camions / capacité)."""


def distances_euclidiennes(coord):
    """coord : dict {noeud: (x, y)}  ->  dict {(i, j): distance} arrondie à 0,1."""
    return {(i, j): round(math.dist(coord[i], coord[j]), 1)
            for i in coord for j in coord if i != j}


def resoudre_tournees(q, Q, K, c, limite_temps=60):
    """
    q : dict {ferme: quantité}   (0 = usine, les fermes ont des numéros >= 1)
    Q : capacité d'un camion
    K : nombre de camions disponibles
    c : dict {(i, j): distance} pour tout i != j
    Renvoie un dict : Z, tournées, statut, temps de calcul.
    """
    fermes = list(q.keys())
    noeuds = [0] + fermes
    arcs = [(i, j) for i in noeuds for j in noeuds if i != j]

    # --- Vérifications rapides avant d'appeler Gurobi (messages plus clairs) ---
    trop_grosses = [f for f in fermes if q[f] > Q]
    if trop_grosses:
        raise ProblemeInfaisable(
            f"Les fermes {trop_grosses} produisent plus que la capacité d'un camion (Q = {Q}).")
    if sum(q.values()) > K * Q:
        raise ProblemeInfaisable(
            f"Quantité totale {sum(q.values())} > K x Q = {K} x {Q} = {K * Q} : "
            "pas assez de camions.")

    # --- Modèle (identique à la version vue en cours) ---
    m = gp.Model("CVRP")
    m.Params.OutputFlag = 0
    m.Params.TimeLimit = limite_temps

    x = m.addVars(arcs, vtype=GRB.BINARY, name="x")
    u = m.addVars(fermes, lb={i: q[i] for i in fermes}, ub=Q, name="u")      # (6)

    m.setObjective(gp.quicksum(c[i, j] * x[i, j] for (i, j) in arcs), GRB.MINIMIZE)

    m.addConstrs(gp.quicksum(x[i, j] for i in noeuds if i != j) == 1 for j in fermes)  # (1)
    m.addConstrs(gp.quicksum(x[i, j] for j in noeuds if j != i) == 1 for i in fermes)  # (2)
    m.addConstr(gp.quicksum(x[0, j] for j in fermes) <= K)                              # (3)
    m.addConstr(gp.quicksum(x[i, 0] for i in fermes)
                == gp.quicksum(x[0, j] for j in fermes))                                # (4)
    m.addConstrs(u[j] >= u[i] + q[j] - Q * (1 - x[i, j])                                # (5)
                 for i in fermes for j in fermes if i != j)

    debut = time.perf_counter()
    m.optimize()
    duree = time.perf_counter() - debut

    if m.Status == GRB.INFEASIBLE:
        raise ProblemeInfaisable("Gurobi n'a trouvé aucune solution réalisable.")
    if m.SolCount == 0:
        raise ProblemeInfaisable("Aucune solution trouvée dans la limite de temps.")

    # --- Reconstruire les tournées à partir des x[i, j] = 1 ---
    tournees = []
    for j in fermes:
        if x[0, j].X > 0.5:
            t, k = [0, j], j
            while k != 0:
                k = next(l for l in noeuds if l != k and x[k, l].X > 0.5)
                t.append(k)
            tournees.append(t)

    return {
        "Z": m.ObjVal,
        "tournees": tournees,
        "optimal": m.Status == GRB.OPTIMAL,   # False si arrêt par limite de temps
        "temps_calcul_s": round(duree, 3),
    }
