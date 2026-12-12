"""Résolution du modèle, reconstruction des tournées, indicateurs.

Exemple en ligne de commande (depuis la racine du dépôt) :
    python -m collecte_fraicheur.solver collecte_fraicheur/data/sample_input.json
"""
from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass, field
from typing import Callable

import gurobipy as gp
from gurobipy import GRB

from .economics import Delivery, Ledger, summarize
from .graph import RoadGraph, build_graph
from .model import END, FarmTodo, Start, build_model, set_limits, static_starts, static_todo
from .schema import HUB_ID, CollectionInput, CollectionOutput, Route, Stop, format_hour


STALL_WORK = 2.5   # arrêt si la meilleure solution n'a pas progressé depuis ce travail (≈ s)
THREADS = 2        # nombre fixe : même résultat sur toutes les machines (PC 12 cœurs : 12 s contre 21 s en auto)


def _stop_when_stalled(stall: float):
    def cb(model, where):
        if where != GRB.Callback.MIP or model.cbGet(GRB.Callback.MIP_SOLCNT) == 0:
            return
        best, work = model.cbGet(GRB.Callback.MIP_OBJBST), model.cbGet(GRB.Callback.WORK)
        if model._best is None or abs(best - model._best) > 1e-6 * max(1.0, abs(best)):
            model._best, model._since = best, work
        elif work - model._since > stall:
            model.terminate()
    return cb


@dataclass
class Plan:
    status: str                       # optimal | feasible | infeasible | error
    message: str = ""
    routes: list = field(default_factory=list)    # [(clé du départ, [fermes])]
    objective: float | None = None
    gap: float | None = None
    solve_time_s: float = 0.0
    size: dict = field(default_factory=dict)


def optimise(inp: CollectionInput, g: RoadGraph, starts: list[Start], todo: dict[str, FarmTodo],
             factor: float, objective: str | None = None, time_limit: float | None = None,
             hint: list | None = None, more_hints: list | None = None,
             stall: float | None = STALL_WORK, env=None, threads: int | None = None) -> Plan:
    """Résout le modèle pour un instantané (départs des camions, fermes restantes).
    hint, more_hints : tournées [(départ, [fermes ou 'HUB'])] utilisées comme solutions de départ."""
    try:
        m, v, data = build_model(inp, g, starts, todo, factor, objective, env=env)
        m.Params.Threads = threads or THREADS
        if time_limit is not None:
            set_limits(m, time_limit)
        if m.IsMultiObj:
            # approche distance : le kilométrage minimal est atteint très vite (mesuré : 2 unités)
            set_limits(m, min(3.0, time_limit if time_limit is not None else inp.solver.time_limit))
        starts_list = [h for h in ([hint] if hint else []) + list(more_hints or []) if h]
        if len(starts_list) == 1:
            _set_start(v["x"], data["reloads"], starts_list[0])
        elif starts_list:
            m.NumStart = len(starts_list)            # plusieurs solutions de départ : Gurobi garde la meilleure
            m.update()
            for i, h in enumerate(starts_list):
                m.Params.StartNumber = i
                _set_start(v["x"], data["reloads"], h)
        size = {"variables": m.NumVars, "constraints": m.NumConstrs, "arcs": len(data["arcs"]),
                "farms": len(todo), "factor": round(factor, 3)}
        t0 = time.perf_counter()
        if stall and not m.IsMultiObj:
            m._best, m._since = None, 0.0
            m.optimize(_stop_when_stalled(stall))
        else:
            m.optimize()
        dt = round(time.perf_counter() - t0, 3)
    except gp.GurobiError as e:
        if e.errno == 10010:
            return Plan("error", "Modèle trop grand pour la licence gratuite de Gurobi (pip, 2000 variables / "
                                 "2000 contraintes). Réduisez road.neighbours (ex. 6) ou le nombre de fermes, "
                                 "ou utilisez la licence académique.")
        return Plan("error", f"Erreur Gurobi {e.errno} : {e.message}")

    if m.Status == GRB.INFEASIBLE:
        return Plan("infeasible", "Modèle infaisable (vérifier les fenêtres de temps et l'heure de fermeture).",
                    solve_time_s=dt, size=size)
    if m.SolCount == 0:
        return Plan("infeasible", "Aucune solution trouvée dans la limite de temps.", solve_time_s=dt, size=size)

    x = v["x"]
    nxt: dict[str, list[str]] = {}
    for (i, j), var in x.items():
        if var.X > 0.5:
            nxt.setdefault(i, []).append(j)
    routes = []
    for s in starts:
        for first in nxt.get(s.key, []):
            seq, k = [], first
            while k != END:
                seq.append(HUB_ID if k in data["reloads"] else k)
                k = nxt[k][0]
            routes.append((s.key, seq))

    status = "optimal" if m.Status == GRB.OPTIMAL else "feasible"   # WORK_LIMIT / TIME_LIMIT
    gap = None
    if m.IsMIP and not m.IsMultiObj:
        gap = round(m.MIPGap, 4) if m.MIPGap < 1e9 else None
    return Plan(status, "" if status == "optimal" else "Meilleure solution trouvée (arrêt sans amélioration ou limite de calcul).",
                routes, round(m.ObjVal, 2), gap, dt, size)


def _set_start(x, reloads, hint):
    copies = iter(reloads)
    for skey, seq in hint:
        prev = skey
        for j in seq:
            node = next(copies, None) if j == HUB_ID else j
            if node is None or (prev, node) not in x:
                break
            x[prev, node].Start = 1
            prev = node
        else:
            if (prev, END) in x:
                x[prev, END].Start = 1


def timeline(inp: CollectionInput, g: RoadGraph, node: str, start_time: float, seq: list[str],
             litres: dict[str, float], ready: dict[str, float], factor_at: Callable[[float], float],
             load: float = 0.0, delay_departure: bool = True):
    """Horaires au plus tôt d'une tournée ('HUB' dans seq = passage pour vider la citerne).
    Au départ du hub, le camion part juste à temps pour la première ferme.
    Renvoie (départ, arrêts, arrivées au hub, km)."""
    unload = inp.hub.unload_min / 60

    def leave_hub(t, nxt):
        if delay_departure and nxt is not None and nxt != HUB_ID:
            return max(t, ready[nxt] - g.hours(HUB_ID, nxt, factor_at(t)))
        return t

    first = seq[0] if seq else None
    dep = leave_hub(start_time, first) if node == HUB_ID else start_time
    tcur, here, km, stops, returns, trip = dep, node, 0.0, [], [], 1
    for n, j in enumerate(seq):
        arr = tcur + g.hours(here, j, factor_at(tcur))
        km += g.dist(here, j)
        if j == HUB_ID:
            returns.append(round(arr, 3))
            load, trip = 0.0, trip + 1
            nxt = seq[n + 1] if n + 1 < len(seq) else None
            tcur, here = leave_hub(arr + unload, nxt), HUB_ID
            continue
        pick = max(arr, ready[j])
        leave = pick + g.service_h(j, litres[j])
        load += litres[j]
        stops.append(Stop(farm=j, trip=trip, arrival=round(arr, 3), pickup=round(pick, 3),
                          departure=round(leave, 3), litres=litres[j], load_after=load))
        tcur, here = leave, j
    if here != HUB_ID or not returns:
        returns.append(round(tcur + g.hours(here, HUB_ID, factor_at(tcur)), 3))
        km += g.dist(here, HUB_ID)
    return dep, stops, returns, km


def hint_from(out: CollectionOutput) -> list:
    """Tournées d'une solution précédente, réutilisables comme point de départ (warm start)."""
    return [("S0", r.path[1:-1]) for r in out.routes]


def solve(inp: CollectionInput, hint: list | None = None, more_hints: list | None = None,
          env=None, threads: int | None = None) -> CollectionOutput:
    g = build_graph(inp)
    starts, todo = static_starts(inp), static_todo(inp)
    factor = inp.road.planning_factor(inp.hub.open_time, inp.hub.close_time)
    plan = optimise(inp, g, starts, todo, factor, hint=hint, more_hints=more_hints, env=env, threads=threads)
    if plan.status in ("infeasible", "error"):
        return CollectionOutput(status=plan.status, message=plan.message, solve_time_s=plan.solve_time_s,
                                model_size=plan.size)

    litres = {f.id: f.litres for f in inp.farms}
    ready = {f.id: f.ready_time for f in inp.farms}
    led = Ledger()
    routes: list[Route] = []
    fl = inp.fleet
    timed = []
    for _, seq in plan.routes:
        # Même trafic constant que le solveur ; le profil heure par heure est joué par engine.py
        dep, stops, returns, km = timeline(inp, g, HUB_ID, inp.hub.open_time, seq, litres, ready,
                                           lambda _t: factor)
        timed.append((dep, seq, stops, returns, km))
    timed.sort(key=lambda r: r[0])
    collected = set()
    for n, (dep, seq, stops, returns, km) in enumerate(timed, 1):
        ret = returns[-1]
        hours = ret - dep
        cost = fl.cost_per_km * km + fl.driver_per_hour * hours
        routes.append(Route(truck=n, path=[HUB_ID, *seq, HUB_ID], stops=stops, departure=round(dep, 3),
                            hub_returns=returns, return_time=round(ret, 3), km=round(km, 1),
                            hours=round(hours, 2), litres=sum(litres[j] for j in seq if j != HUB_ID),
                            cost=round(cost + fl.fixed_cost, 2)))
        led.km += km
        led.driver_hours += hours
        led.trucks_used.add(n)
        led.truck_cost[n] = cost + fl.fixed_cost
        for st in stops:
            led.deliveries.append(Delivery(st.farm, st.litres, n, st.pickup, returns[st.trip - 1]))
            collected.add(st.farm)
    led.left = {f.id: f.litres for f in inp.farms if f.id not in collected}

    kpis, farms, integration = summarize(inp, led)
    return CollectionOutput(status=plan.status, message=plan.message, optimal=plan.status == "optimal",
                            gap=plan.gap, objective=plan.objective, solve_time_s=plan.solve_time_s,
                            model_size=plan.size, kpis=kpis, routes=routes, farms=farms, integration=integration)


def print_result(out: CollectionOutput) -> None:
    print(f"Statut : {out.status}  {out.message}")
    if out.kpis is None:
        return
    k = out.kpis
    print(f"Modèle : {out.model_size}  ·  {out.solve_time_s} s  ·  écart {out.gap}")
    print(f"Profit : {k.profit} DT   (valeur du lait {k.milk_value}, achat {k.purchase_cost}, carburant {k.fuel_cost}, "
          f"entretien {k.maintenance_cost}, chauffeurs {k.driver_cost}, camions {k.fixed_cost}, "
          f"pénalité {k.uncollected_penalty}, élimination {k.disposal_cost})")
    print(f"Collecté : {k.litres_collected:.0f} / {k.litres_total:.0f} L   par classe {k.litres_by_class}   "
          f"âge moyen {k.avg_age_h} h   {k.total_km} km   {k.trucks_used} camions\n")
    for r in out.routes:
        trajet = " → ".join("HUB" if j == HUB_ID else f"{j}@{format_hour(next(s.pickup for s in r.stops if s.farm == j))}"
                            for j in r.path[1:-1])
        print(f"  Camion {r.truck}: départ {format_hour(r.departure)}  {trajet}  retour {format_hour(r.return_time)}"
              f"  · {r.litres:.0f} L · {r.km} km · {r.cost} DT")
    left = [f.farm for f in out.farms if not f.collected]
    if left:
        print(f"  Laissées : {left}")


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else "collecte_fraicheur/data/sample_input.json"
    with open(path, encoding="utf-8") as f:
        data = CollectionInput.model_validate(json.load(f))
    print_result(solve(data))
