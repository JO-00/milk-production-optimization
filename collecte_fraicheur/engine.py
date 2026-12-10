"""Journée simulée pilotée par événements (même principe que MilkProduction).

L'horloge avance d'un événement au suivant : fin de traite, arrivée d'un camion, déchargement,
lait gâté, bouchons, panne. Quand un camion est libre, la décision vient de l'utilisateur
(mode "simulation"), du solveur ("simplex") ou des deux ("hybrid"). Politique "reoptimisation" :
le solveur est relancé sur l'état courant après chaque imprévu ; "plan_fixe" garde le plan du
matin. Les temps de trajet ont un bruit à graine fixe.
"""
from __future__ import annotations

import copy
import heapq
import math
import random
from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from .economics import Delivery, Ledger, summarize
from .graph import build_graph
from .model import FarmTodo, Start
from .schema import HUB_ID, CollectionInput, format_hour
from .solver import optimise


class Disruption(BaseModel):
    """Perturbation imprévue (le plan du matin ne la connaît pas)."""
    model_config = ConfigDict(extra="forbid")
    type: Literal["breakdown", "late_milking", "traffic"]
    time: Optional[float] = Field(None, description="Heure de la panne / début de l'accident")
    truck: Optional[int] = Field(None, description="Camion en panne (vide : le plus chargé au moment de la panne)")
    farm: Optional[str] = Field(None, description="Ferme dont la traite est en retard")
    delay_h: Optional[float] = Field(None, ge=0, description="Retard de traite (h)")
    end: Optional[float] = Field(None, description="Fin de l'accident")
    factor: Optional[float] = Field(None, gt=0, description="Multiplicateur des trajets pendant l'accident")


def default_disruptions(inp: CollectionInput) -> list[Disruption]:
    """Perturbations d'exemple : une panne en milieu de matinée et un retard de traite."""
    out = []
    if inp.fleet.trucks >= 2:
        out.append(Disruption(type="breakdown", truck=None, time=inp.hub.open_time + 3.0))
    late = sorted(inp.farms, key=lambda f: -f.litres)[0]
    out.append(Disruption(type="late_milking", farm=late.id, delay_h=1.0))
    out.append(Disruption(type="traffic", time=10.0, end=11.5, factor=1.6))
    return out


@dataclass
class Truck:
    id: int
    node: str = HUB_ID
    status: str = "idle"          # idle | travelling | servicing | unloading | broken
    dest: Optional[str] = None
    depart: float = 0.0
    arrive: float = 0.0
    expected: Optional[float] = None
    service_end: float = 0.0
    load: float = 0.0
    onboard: list = field(default_factory=list)   # [(ferme, litres, fin de traite réelle, heure de pompage)]
    used: bool = False
    trips: int = 0
    out_since: Optional[float] = None
    broken: bool = False
    hold: bool = False
    plan: list = field(default_factory=list)      # prochains arrêts prévus (fermes ou 'HUB')
    cost: float = 0.0


class DayEngine:
    def __init__(self, inp: CollectionInput, mode: str = "simplex", policy: str = "reoptimisation",
                 disruptions: Optional[list[Disruption]] = None, noise: float = 0.10, seed: int = 7,
                 replan_threshold_min: float = 10.0, first_time_limit: float = 10.0,
                 replan_time_limit: float = 3.0, morning_plan: Optional[dict] = None) -> None:
        self.inp = inp
        self.g = build_graph(inp)
        self.mode, self.policy = mode, policy
        self.noise, self.rng = noise, random.Random(seed)
        self.threshold = replan_threshold_min / 60
        self.first_tl, self.replan_tl = first_time_limit, replan_time_limit
        self.now = inp.hub.open_time
        self.end_time = inp.hub.close_time
        self.is_finished = self.awaiting_user = False
        self.trucks = {k: Truck(k) for k in range(1, inp.fleet.trucks + 1)}
        self.disruptions = disruptions or []
        self.ledger = Ledger()
        self.need_replan, self.has_plan, self.replans, self.replan_reason = True, False, 0, "plan du matin"
        self.solve_time = 0.0
        self.jams: list[tuple[float, float, float]] = []
        self.final: Optional[dict] = None
        self.morning_plan = morning_plan          # {camion: [arrêts]} : réutiliser un plan du matin déjà calculé
        self._heap: list = []
        self._seq = 0

        P3 = inp.freshness.P3_max_h
        self.farms: dict[str, dict] = {}
        delays = {d.farm: d.delay_h or 0.0 for d in self.disruptions if d.type == "late_milking"}
        for f in inp.farms:
            actual = f.ready_time + delays.get(f.id, 0.0)
            self.farms[f.id] = {"status": "ready" if actual <= self.now else "waiting", "litres": f.litres,
                                "announced": f.ready_time, "known_ready": f.ready_time, "ready": actual,
                                "truck": None}
            if actual > self.now:
                self._push(actual, "READY", farm=f.id)
            if f.id in delays and delays[f.id] > 0:
                self._push(max(self.now, f.ready_time), "LATE", farm=f.id)
            self._push(actual + P3, "SPOIL", farm=f.id)
        for w in inp.road.traffic:
            for t, kind in ((w.start, "TRAFFIC_ON"), (w.end, "TRAFFIC_OFF")):
                if self.now < t < self.end_time:
                    self._push(t, kind, factor=w.factor)
        for d in self.disruptions:
            if d.type == "breakdown" and (d.truck is None or d.truck in self.trucks):
                self._push(max(self.now, d.time or self.now), "BREAKDOWN", truck=d.truck)
            elif d.type == "traffic" and d.time is not None:
                end = d.end if d.end is not None else d.time + 1.0
                self._push(d.time, "JAM_ON", start=d.time, end=end, factor=d.factor or 1.5)
                self._push(end, "JAM_OFF", start=d.time, end=end, factor=d.factor or 1.5)

    # ---------- outils ----------
    def _push(self, t, kind, **data):
        self._seq += 1
        heapq.heappush(self._heap, (t, self._seq, kind, data))

    def factor(self, t: float) -> float:
        f = self.inp.road.factor_at(t)
        for (s, e, k) in self.jams:
            if s <= t < e:
                f = max(f, k)
        return f

    def forecast_factor(self, t: float, horizon_h: float = 3.0) -> float:
        """Trafic moyen prévu sur les prochaines heures (bouchons annoncés, accident en cours
        supposé durer encore 1 h). C'est le facteur que voit le solveur."""
        end = min(self.end_time, t + horizon_h)
        if end <= t:
            return self.factor(t)
        jam = max([1.0] + [k for (s, e, k) in self.jams if s <= t < e])
        n = 60
        pts = [t + (end - t) * (i + 0.5) / n for i in range(n)]
        return sum(max(self.inp.road.factor_at(p), jam if p < t + 1.0 else 1.0) for p in pts) / n

    def _busiest(self) -> Optional[int]:
        """Camion qui a le plus de lait à collecter devant lui (à bord + prochains arrêts prévus)."""
        def work(k: Truck) -> float:
            todo = [s for s in k.plan if s != HUB_ID] + ([k.dest] if k.dest and k.dest != HUB_ID else [])
            return k.load + sum(self.farms[f]["litres"] for f in todo if f in self.farms)
        alive = [k for k in self.trucks.values() if not k.broken]
        if not alive:
            return None
        return max(alive, key=lambda k: (work(k), -k.id)).id

    def _noise(self) -> float:
        if self.noise <= 0:
            return 1.0
        return math.exp(self.rng.gauss(-self.noise ** 2 / 2, self.noise))

    def _label(self, fid: str) -> str:
        return fid if fid == HUB_ID else (self.inp.farm(fid).name or fid)

    def _age(self, fid: str) -> float:
        return max(0.0, self.now - self.farms[fid]["ready"])

    def _free(self) -> list[Truck]:
        return [k for k in self.trucks.values() if k.status == "idle" and not k.hold]

    def _options(self, k: Truck) -> list[str]:
        if k.broken:
            return [HUB_ID] if k.node != HUB_ID else []
        if k.node == HUB_ID and k.trips >= self.inp.fleet.max_trips:
            return []
        opts = [fid for fid, s in self.farms.items()
                if s["status"] in ("waiting", "ready") and s["truck"] is None
                and k.load + s["litres"] <= self.inp.fleet.capacity_l]
        if k.node != HUB_ID:
            opts.append(HUB_ID)
        return opts

    def _decision_name(self, k: Truck, dest: str) -> str:
        if dest == HUB_ID:
            return f"Camion {k.id} → hub (vider {k.load:.0f} L)"
        s = self.farms[dest]
        travel = self.g.hours(k.node, dest, self.factor(self.now))
        dep = max(self.now, s["known_ready"] - travel) if k.node == HUB_ID else self.now
        when = f"prête depuis {self._age(dest):.1f} h" if s["status"] == "ready" else f"prête à {format_hour(s['known_ready'])}"
        leave = f"départ {format_hour(dep)} · " if dep > self.now + 1e-6 else ""
        return (f"Camion {k.id} → {self._label(dest)} · {s['litres']:.0f} L · {when} · "
                f"{leave}arrivée ~{format_hour(dep + travel)}")

    def _sorted_options(self, k: Truck) -> list[str]:
        """Hub d'abord si le camion est chargé, puis les fermes par heure de traite et distance."""
        opts = self._options(k)
        farms = sorted((o for o in opts if o != HUB_ID),
                       key=lambda f: (self.farms[f]["known_ready"], self.g.dist(k.node, f)))
        return ([HUB_ID] if HUB_ID in opts else []) + farms

    # ---------- état ----------
    def get_snapshot(self) -> dict[str, Any]:
        choices = []
        if self.awaiting_user and not self.is_finished:
            # Un camion à la fois (le premier libre)
            free = [k for k in self._free() if self._options(k)]
            if free:
                k = free[0]
                choices = [{"id": f"T{k.id}>{d}", "name": self._decision_name(k, d)} for d in self._sorted_options(k)]
        delivered = {"P1": 0.0, "P2": 0.0, "P3": 0.0, "P4": 0.0}
        fr = self.inp.freshness
        for d in self.ledger.deliveries:
            if d.arrival is not None:
                delivered[fr.classify(d.arrival - self.inp.farm(d.farm).ready_time)] += d.litres
        return {
            "global_time": round(self.now, 3),
            "is_finished": self.is_finished,
            "awaiting_user": self.awaiting_user,
            "mode": self.mode,
            "policy": self.policy,
            "traffic_factor": round(self.factor(self.now), 2),
            "replans": self.replans,
            "trucks": [{"id": k.id, "status": k.status, "node": k.node, "dest": k.dest,
                        "depart": round(k.depart, 3), "arrive": round(k.arrive, 3), "load": k.load,
                        "trips": k.trips, "broken": k.broken, "plan": list(k.plan)}
                       for k in self.trucks.values()],
            "farms": [{"id": fid, "status": s["status"], "litres": s["litres"], "truck": s["truck"],
                       "ready": round(s["known_ready"], 3),
                       "age_h": round(self._age(fid), 2) if s["status"] in ("ready", "assigned") else None,
                       "age_class": fr.classify(self._age(fid)) if s["status"] in ("ready", "assigned") else None}
                      for fid, s in self.farms.items()],
            "delivered_by_class": delivered,
            "km": round(self.ledger.km, 1),
            "available_decisions": choices,
            "result": self.final,
        }

    def _ev(self, etype: str, **kw) -> dict:
        return {"type": etype, "time": round(self.now, 3), **kw}

    def _auto(self, tid: str, name: str) -> dict:
        return self._ev("AUTO_FIRED", transition_id=tid, transition_name=name, snapshot=self.get_snapshot())

    # ---------- décisions ----------
    def _dispatch(self, k: Truck, dest: str, source: str) -> dict:
        fl = self.inp.fleet
        dep = self.now
        if k.node == HUB_ID and dest != HUB_ID:
            # partir juste à temps pour ne pas attendre devant la ferme
            dep = max(self.now, self.farms[dest]["known_ready"] - self.g.hours(HUB_ID, dest, self.factor(self.now)))
            if not k.used:
                k.used = True
                self.ledger.trucks_used.add(k.id)
                k.cost += fl.fixed_cost
            k.out_since = dep
        slow = 2.0 if k.broken else 1.0          # un camion en panne rentre au ralenti
        base = self.g.hours(k.node, dest, self.factor(dep)) * slow
        km = self.g.dist(k.node, dest)
        self.ledger.km += km
        k.cost += fl.cost_per_km * km
        k.status, k.dest, k.depart = "travelling", dest, dep
        k.expected = dep + base
        k.arrive = dep + base * self._noise()
        if dest != HUB_ID:
            self.farms[dest]["truck"] = k.id
            if self.farms[dest]["status"] in ("waiting", "ready"):
                self.farms[dest]["status"] = "assigned" if self.farms[dest]["status"] == "ready" else "waiting"
        self._push(k.arrive, "ARRIVE", truck=k.id)
        name = (f"Camion {k.id} → {self._label(dest)}" + (" (panne, retour au ralenti)" if k.broken else "")
                + (f" · départ {format_hour(dep)}" if dep > self.now + 1e-6 else ""))
        return self._ev("ACTION_FIRED", source=source, transition_id=f"T{k.id}>{dest}",
                        transition_name=name, snapshot=self.get_snapshot())

    def _replan(self) -> dict:
        """Relance le solveur sur l'état actuel (instantané du graphe)."""
        inp, fl, P3 = self.inp, self.inp.fleet, self.inp.freshness.P3_max_h
        starts, owner, hint = [], {}, []
        committed = set()
        groups: dict[tuple, Start] = {}

        def hub_group(time, fixed, reloads, truck):
            key = (round(time, 4), fixed, reloads)
            if key not in groups:
                groups[key] = Start(key=f"G{len(groups)}", node=HUB_ID, time=time, fixed_cost=fixed,
                                    count=0, reloads=reloads)
            gs = groups[key]
            gs.count += 1
            gs.trucks.append(truck.id)
            return gs

        for k in self.trucks.values():
            if k.broken:
                continue
            left_trips = fl.max_trips - k.trips
            if k.status == "idle" and k.node == HUB_ID:
                if left_trips >= 1:
                    gs = hub_group(self.now, 0.0 if k.used else fl.fixed_cost, left_trips - 1, k)
                    hint.append((gs.key, [s for s in k.plan]))
                continue
            if k.status in ("travelling", "unloading") and (k.dest == HUB_ID or k.status == "unloading"):
                end = (k.expected if k.status == "travelling" else self.now) + inp.hub.unload_min / 60
                if left_trips - 1 >= 1:
                    gs = hub_group(max(self.now, end), 0.0, left_trips - 2, k)
                    hint.append((gs.key, [s for s in k.plan]))
                continue
            # camion en tournée : il repartira de sa ferme actuelle ou de sa destination
            onboard = [(f, l, r) for (f, l, r, _) in k.onboard]
            load = k.load
            if k.status == "idle":
                node, time = k.node, self.now
            elif k.status == "servicing":
                node, time = k.node, k.service_end
                f = self.farms[node]
                onboard.append((node, f["litres"], f["ready"]))
                load += f["litres"]
                committed.add(node)
            else:   # en route vers une ferme : la collecte est engagée
                node = k.dest
                f = self.farms[node]
                arr = max(k.expected, f["known_ready"])
                time = arr + self.g.service_h(node, f["litres"])
                if f["status"] in ("waiting", "ready", "assigned"):
                    onboard.append((node, f["litres"], f["ready"]))
                    load += f["litres"]
                committed.add(node)
            s = Start(key=f"T{k.id}", node=node, time=time, load=load, onboard=onboard, fixed_cost=0.0,
                      count=1, trucks=[k.id], reloads=max(0, left_trips - 1))
            starts.append(s)
            hint.append((s.key, [x for x in k.plan]))
        starts += list(groups.values())
        for s in starts:
            owner[s.key] = list(s.trucks)

        todo = {}
        for fid, f in self.farms.items():
            if f["status"] in ("waiting", "ready") and f["truck"] is None and fid not in committed:
                fm = inp.farm(fid)
                latest = f["known_ready"] + P3 if fm.latest_pickup is None else min(fm.latest_pickup, f["known_ready"] + P3)
                todo[fid] = FarmTodo(f["litres"], max(f["known_ready"], self.now) if f["status"] == "waiting"
                                     else f["known_ready"], latest, inp.purchase(fm))
        first = not self.has_plan
        if first and self.morning_plan is not None:
            # Plan du matin fourni (même point de départ pour tous les pilotages)
            for k in self.trucks.values():
                k.plan = list(self.morning_plan.get(k.id, []))
            self.has_plan, self.need_replan = True, False
            self.replans += 1
            ev = self._ev("REPLAN", reason="plan du matin (partagé)", status="reused", objective=None,
                          solve_time_s=0.0, size={}, plan={k.id: list(k.plan) for k in self.trucks.values()})
            self.replan_reason = ""
            return ev
        plan = optimise(inp, self.g, starts, todo, self.forecast_factor(self.now),
                        time_limit=self.first_tl if first else self.replan_tl, hint=None if first else hint)
        self.solve_time += plan.solve_time_s
        self.replans += 1
        self.has_plan, self.need_replan = True, False
        check = {}
        if plan.status in ("optimal", "feasible"):
            new = {k.id: [] for k in self.trucks.values()}
            used = {key: 0 for key in owner}
            for key, seq in plan.routes:
                trucks = owner.get(key, [])
                if used[key] < len(trucks):
                    new[trucks[used[key]]] = list(seq)
                    used[key] += 1
            accept = True
            if not first:
                # Le nouveau plan n'est adopté que s'il fait mieux une fois simulé avec le vrai trafic
                current = {k.id: list(k.plan) for k in self.trucks.values()}
                v_cur, v_new = self._simulate(current), self._simulate(new)
                accept = v_new >= v_cur - 1e-6
                check = {"predicted_current": round(v_cur, 2), "predicted_new": round(v_new, 2), "accepted": accept}
            if accept:
                for k in self.trucks.values():
                    k.plan = new[k.id]
        ev = self._ev("REPLAN", reason=self.replan_reason, status=plan.status, objective=plan.objective,
                      solve_time_s=plan.solve_time_s, size=plan.size, **check,
                      plan={k.id: list(k.plan) for k in self.trucks.values()})
        self.replan_reason = ""
        return ev

    def _simulate(self, plans: dict) -> float:
        """Profit de fin de journée en suivant `plans` à partir de maintenant, avec le vrai profil
        de trafic mais sans bruit ni imprévu futur."""
        sim = copy.deepcopy(self, memo={id(self.inp): self.inp, id(self.g): self.g})
        sim.noise, sim.policy, sim.mode = 0.0, "plan_fixe", "simplex"
        sim.awaiting_user, sim.has_plan, sim.need_replan, sim.morning_plan = False, True, False, None
        for k in sim.trucks.values():
            k.plan, k.hold = list(plans.get(k.id, [])), False
        known = ("ARRIVE", "SERVICE_DONE", "UNLOADED", "TRAFFIC_ON", "TRAFFIC_OFF", "JAM_OFF")
        sim._heap = [ev for ev in sim._heap if ev[2] in known]       # pas de panne / retard / accident à venir
        heapq.heapify(sim._heap)
        P3 = self.inp.freshness.P3_max_h
        for fid, f in sim.farms.items():
            if f["status"] == "waiting":
                f["ready"] = f["known_ready"]                         # on croit l'heure annoncée
                if f["ready"] > sim.now:
                    sim._push(f["ready"], "READY", farm=fid)
            if f["status"] in ("waiting", "ready", "assigned"):
                sim._push(max(sim.now, f["ready"] + P3), "SPOIL", farm=fid)
        sim.advance()
        return sim.final["kpis"]["profit"]

    def _trigger(self, reason: str) -> None:
        if self.policy == "reoptimisation" and self.has_plan:
            self.need_replan = True
            self.replan_reason = (self.replan_reason + " ; " if self.replan_reason else "") + reason

    def _next_stop(self, k: Truck) -> Optional[str]:
        while k.plan:
            s = k.plan[0]
            if s == HUB_ID:
                if k.node == HUB_ID:      # déjà au hub : passage inutile
                    k.plan.pop(0)
                    continue
                return k.plan.pop(0)
            f = self.farms[s]
            if f["status"] in ("waiting", "ready") and f["truck"] is None \
                    and k.load + f["litres"] <= self.inp.fleet.capacity_l:
                return k.plan.pop(0)
            k.plan.pop(0)                 # arrêt devenu impossible (gâté, pris, citerne pleine)
        return None

    def _auto_dispatch(self, source: str) -> list[dict]:
        events = []
        if not self.has_plan or (self.need_replan and self.policy == "reoptimisation") or source == "HYBRID_SIMPLEX":
            if source == "HYBRID_SIMPLEX":
                self.replan_reason = self.replan_reason or "demande de l'utilisateur"
            events.append(self._replan())
        for k in self._free():
            nxt = self._next_stop(k)
            if nxt is None and k.node != HUB_ID:
                nxt = HUB_ID
            if nxt is None:
                k.hold = True
            else:
                events.append(self._dispatch(k, nxt, source))
        return events

    # ---------- événements ----------
    def _process(self, kind: str, d: dict) -> Optional[dict]:
        fr, fl = self.inp.freshness, self.inp.fleet
        if kind == "READY":
            f = self.farms[d["farm"]]
            if f["status"] == "waiting":
                f["status"] = "ready" if f["truck"] is None else "assigned"
            return self._auto(f"READY_{d['farm']}", f"Traite terminée à {self._label(d['farm'])} ({f['litres']:.0f} L)")
        if kind == "LATE":
            f = self.farms[d["farm"]]
            f["known_ready"] = f["ready"]
            self._trigger(f"retard de traite à {d['farm']}")
            return self._auto(f"LATE_{d['farm']}", f"Retard de traite à {self._label(d['farm'])} : prête à "
                                                   f"{format_hour(f['ready'])}")
        if kind == "SPOIL":
            f = self.farms[d["farm"]]
            if f["status"] in ("waiting", "ready", "assigned"):
                f["status"] = "spoiled"
                self._trigger(f"lait gâté à {d['farm']}")
                return self._auto(f"SPOIL_{d['farm']}", f"Lait gâté à {self._label(d['farm'])} ({f['litres']:.0f} L "
                                                        f"→ pollution)")
            return None
        if kind in ("TRAFFIC_ON", "TRAFFIC_OFF"):
            # Bouchons annoncés : déjà dans la prévision du solveur, pas de ré-optimisation
            txt = f"Bouchons : trajets ×{d['factor']}" if kind == "TRAFFIC_ON" else "Fin des bouchons"
            return self._auto(kind, txt)
        if kind in ("JAM_ON", "JAM_OFF"):
            jam = (d["start"], d["end"], d["factor"])
            if kind == "JAM_ON":
                self.jams.append(jam)
            elif jam in self.jams:
                self.jams.remove(jam)
            self._trigger("accident")
            return self._auto(kind, f"Accident : trajets ×{d['factor']}" if kind == "JAM_ON" else "Route dégagée")
        if kind == "BREAKDOWN":
            tid = d["truck"] if d["truck"] is not None else self._busiest()
            if tid is None:
                return None
            k = self.trucks[tid]
            k.broken = True
            k.plan = []
            if k.status == "idle" and k.node == HUB_ID:
                k.status = "broken"
            self._trigger(f"panne du camion {k.id}")
            return self._auto(f"BREAKDOWN_T{k.id}", f"Panne du camion {k.id} : il termine son trajet puis "
                                                     f"rentre au hub au ralenti")
        if kind == "ARRIVE":
            k = self.trucks[d["truck"]]
            late = k.expected is not None and abs(self.now - k.expected) > self.threshold
            k.node, k.dest = k.dest, None
            if k.node == HUB_ID:
                for (fid, litres, ready, pickup) in k.onboard:
                    self.ledger.deliveries.append(Delivery(fid, litres, k.id, pickup, self.now))
                summary = ", ".join(f"{fid} {fr.classify(self.now - ready)}" for fid, _, ready, _ in k.onboard)
                unloaded = k.load
                k.onboard, k.load, k.trips = [], 0.0, k.trips + 1
                if k.out_since is not None:
                    hours = self.now - k.out_since
                    self.ledger.driver_hours += hours
                    k.cost += fl.driver_per_hour * hours
                    k.out_since = None
                k.status = "unloading"
                self._push(self.now + self.inp.hub.unload_min / 60, "UNLOADED", truck=k.id)
                if late:
                    self._trigger(f"camion {k.id} en écart avec le plan")
                return self._auto(f"UNLOAD_T{k.id}", f"Camion {k.id} au hub : {unloaded:.0f} L ({summary or 'vide'})")
            f = self.farms[k.node]
            if f["status"] in ("spoiled", "collected") or (f["truck"] not in (None, k.id)):
                k.status = "idle"
                self._trigger(f"rien à collecter à {k.node}")
                return self._auto(f"ARRIVE_T{k.id}_{k.node}", f"Camion {k.id} à {self._label(k.node)} : rien à collecter")
            pickup = max(self.now, f["ready"])
            if f["ready"] > self.now + self.threshold:
                late = True
            k.status = "servicing"
            k.service_end = pickup + self.g.service_h(k.node, f["litres"])
            f["status"], f["truck"] = "collecting", k.id
            f["pickup"] = pickup
            self._push(k.service_end, "SERVICE_DONE", truck=k.id)
            if late:
                self._trigger(f"camion {k.id} en écart avec le plan")
            wait = f" (attend la fin de traite jusqu'à {format_hour(pickup)})" if pickup > self.now + 1e-6 else ""
            return self._auto(f"ARRIVE_T{k.id}_{k.node}", f"Camion {k.id} arrive à {self._label(k.node)}{wait}")
        if kind == "SERVICE_DONE":
            k = self.trucks[d["truck"]]
            f = self.farms[k.node]
            f["status"] = "collected"
            k.onboard.append((k.node, f["litres"], f["ready"], f["pickup"]))
            k.load += f["litres"]
            k.status = "idle"
            return self._auto(f"COLLECT_T{k.id}_{k.node}", f"Camion {k.id} a pompé {f['litres']:.0f} L à "
                                                           f"{self._label(k.node)} (lait âgé de {self._age(k.node):.1f} h)")
        if kind == "UNLOADED":
            k = self.trucks[d["truck"]]
            k.status = "broken" if k.broken else "idle"
            return None
        return None

    def _finish(self, events: list) -> None:
        led = self.ledger
        for k in self.trucks.values():
            for (fid, litres, ready, pickup) in k.onboard:      # jamais arrivé avant la fermeture
                led.deliveries.append(Delivery(fid, litres, k.id, pickup, None))
            if k.status == "servicing" and k.node in self.farms and self.farms[k.node]["status"] == "collecting":
                f = self.farms[k.node]
                led.deliveries.append(Delivery(k.node, f["litres"], k.id, f["pickup"], None))
                f["status"] = "collected"
            if k.out_since is not None:
                led.driver_hours += self.end_time - k.out_since
                k.cost += self.inp.fleet.driver_per_hour * (self.end_time - k.out_since)
        led.left = {fid: f["litres"] for fid, f in self.farms.items() if f["status"] not in ("collected",)}
        led.truck_cost = {k.id: k.cost for k in self.trucks.values() if k.used}
        kpis, farms, integration = summarize(self.inp, led)
        self.is_finished, self.awaiting_user = True, False
        self.final = {"kpis": kpis.model_dump(), "farms": [f.model_dump() for f in farms],
                      "integration": integration.model_dump(), "replans": self.replans,
                      "solve_time_s": round(self.solve_time, 2)}
        events.append(self._ev("TIME_REACHED", snapshot=self.get_snapshot()))

    # ---------- boucle ----------
    def advance(self) -> list[dict]:
        events: list[dict] = []
        guard = 0
        while not self.is_finished:
            guard += 1
            if guard > 5000:
                raise RuntimeError("Boucle de simulation anormalement longue.")
            free = self._free()
            for k in free:                      # camion en panne libre à une ferme : retour forcé
                if k.broken and k.node != HUB_ID:
                    events.append(self._dispatch(k, HUB_ID, "AUTO"))
            free = self._free()
            decidable = [k for k in free if self._options(k)]
            for k in free:
                if k not in decidable:
                    k.hold = True
            if decidable:
                if self.mode == "simplex":
                    events.extend(self._auto_dispatch("SIMPLEX"))
                    continue
                self.awaiting_user = True
                events.append(self._ev("DECISION_REQUIRED", snapshot=self.get_snapshot()))
                break
            if not self._heap or self._heap[0][0] > self.end_time:
                if self.now < self.end_time:
                    events.append(self._ev("CLOCK_JUMP", from_time=round(self.now, 3), to_time=self.end_time,
                                           dt=round(self.end_time - self.now, 3)))
                    self.now = self.end_time
                self._finish(events)
                break
            t, _, kind, data = heapq.heappop(self._heap)
            if t > self.now + 1e-9:
                events.append(self._ev("CLOCK_JUMP", from_time=round(self.now, 3), to_time=round(t, 3),
                                       dt=round(t - self.now, 3)))
                self.now = t
            ev = self._process(kind, data)
            if ev:
                events.append(ev)
            for k in self.trucks.values():      # l'attente dure jusqu'au prochain événement
                k.hold = False
        return events

    def submit_action(self, action: Optional[str]) -> list[dict]:
        if self.is_finished:
            raise ValueError("La journée est terminée.")
        self.awaiting_user = False
        events: list[dict] = []
        if action == "SIMPLEX":
            if self.mode != "hybrid":
                raise ValueError("L'action SIMPLEX n'existe qu'en mode hybride.")
            events.extend(self._auto_dispatch("HYBRID_SIMPLEX"))
        elif action in (None, "WAIT"):
            for k in self._free():
                k.hold = True
            events.append(self._ev("WAIT", source="USER"))
        else:
            try:
                tk, dest = action.split(">")
                k = self.trucks[int(tk.lstrip("T"))]
            except (ValueError, KeyError):
                raise ValueError(f"Action inconnue : {action}")
            if k not in self._free() or dest not in self._options(k):
                valid = [c["id"] for c in self.get_snapshot()["available_decisions"]]
                raise ValueError(f"Action impossible : {action}. Actions possibles : {valid}")
            events.append(self._dispatch(k, dest, "USER"))
        events.extend(self.advance())
        return events

    def topology(self) -> dict:
        nodes = [{"id": HUB_ID, "name": "Hub", "x": self.inp.hub.x, "y": self.inp.hub.y, "kind": "hub"}]
        nodes += [{"id": f.id, "name": f.name or f.id, "x": f.x, "y": f.y, "kind": "farm", "litres": f.litres,
                   "ready": f.ready_time} for f in self.inp.farms]
        return {"nodes": nodes, "edges": self.g.edges()}


def run_day(inp: CollectionInput, policy: str, disruptions, noise: float, seed: int,
            objective: Optional[str] = None, morning_plan: Optional[dict] = None, **kw) -> dict:
    """Joue une journée complète en mode simplex et renvoie le résultat final (+ le plan du matin)."""
    if objective:
        inp = inp.model_copy(deep=True)
        inp.solver.objective = objective
    eng = DayEngine(inp, mode="simplex", policy=policy, disruptions=disruptions, noise=noise, seed=seed,
                    morning_plan=morning_plan, **kw)
    events = eng.advance()
    first = next((e for e in events if e["type"] == "REPLAN"), None)
    plan = {int(k): v for k, v in first["plan"].items()} if first else {}
    return {**eng.final, "morning_plan": plan}


RUNS = [
    ("plan_fixe_distance", "Approche classique : plan du matin au moindre kilométrage, jamais modifié",
     "plan_fixe", "distance"),
    ("plan_fixe", "Plan du matin qui valorise la fraîcheur, jamais modifié", "plan_fixe", "profit"),
    ("reoptimisation", "Même plan du matin + ré-optimisation à chaque écart (horizon glissant)",
     "reoptimisation", "profit"),
]


def compare_policies(inp: CollectionInput, disruptions, noise: float = 0.10, seed: int = 7) -> dict:
    """Rejoue la même journée (même graine) avec trois pilotages. Le plan fixe et la
    ré-optimisation partent du même plan du matin."""
    runs, rows = [], []
    base = None
    shared = None
    for name, desc, policy, objective in RUNS:
        res = run_day(inp, policy, disruptions, noise, seed, objective,
                      morning_plan=shared if objective == "profit" else None)
        if objective == "profit" and shared is None:
            shared = res["morning_plan"]
        k = res["kpis"]
        runs.append({"name": name, "description": desc, **res})
        row = {"name": name, "description": desc, "profit": k["profit"], "litres_collected": k["litres_collected"],
               "litres_left": k["litres_left"], "fresh_share": k["fresh_share"], "km": k["total_km"],
               "replans": res["replans"], "solve_time_s": res["solve_time_s"],
               "litres_by_class": k["litres_by_class"]}
        if base is None:
            base = k["profit"]
        else:
            row["delta_profit"] = round(k["profit"] - base, 2)
        rows.append(row)
    return {"runs": runs, "comparison": rows}
