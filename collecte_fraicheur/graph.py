"""Graphe routier : distances, temps de trajet, arcs autorisés (k plus proches voisins), temps de service."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

from .schema import HUB_ID, CollectionInput


@dataclass
class RoadGraph:
    inp: CollectionInput
    pos: dict[str, tuple[float, float]] = field(default_factory=dict)
    km: dict[tuple[str, str], float] = field(default_factory=dict)
    farm_arcs: set[tuple[str, str]] = field(default_factory=set)   # arcs ferme -> ferme autorisés

    @property
    def farms(self) -> list[str]:
        return [f.id for f in self.inp.farms]

    def dist(self, i: str, j: str) -> float:
        if i == j:
            return 0.0
        if (i, j) in self.km:
            return self.km[i, j]
        # Arc hors du graphe creux (choix manuel dans la simulation) : vol d'oiseau × détour
        return math.dist(self.pos[i], self.pos[j]) * self.inp.road.detour_factor

    def hours(self, i: str, j: str, factor: float = 1.0) -> float:
        return self.dist(i, j) / self.inp.fleet.speed_kmh * factor

    def service_h(self, fid: str, litres: float | None = None) -> float:
        fl = self.inp.fleet
        if litres is None:
            litres = self.inp.farm(fid).litres
        return (fl.service_fixed_min + litres / fl.pump_l_per_min) / 60

    def arc_cost(self, i: str, j: str, factor: float = 1.0) -> float:
        """Coût d'un trajet : carburant + entretien (par km) + chauffeur (par heure)."""
        fl = self.inp.fleet
        return fl.cost_per_km * self.dist(i, j) + fl.driver_per_hour * self.hours(i, j, factor)

    def edges(self) -> list[dict]:
        """Arcs non orientés pour l'affichage (front)."""
        seen, out = set(), []
        for (i, j) in sorted(self.farm_arcs):
            key = tuple(sorted((i, j)))
            if key not in seen:
                seen.add(key)
                out.append({"source": key[0], "target": key[1], "km": round(self.dist(i, j), 1)})
        return out


def build_graph(inp: CollectionInput) -> RoadGraph:
    g = RoadGraph(inp=inp)
    g.pos[HUB_ID] = (inp.hub.x, inp.hub.y)
    for f in inp.farms:
        g.pos[f.id] = (f.x, f.y)
    nodes = list(g.pos)
    farms = g.farms

    if inp.road.distances:
        # Distances réelles : seuls ces arcs (et leur sens inverse) existent
        for a in inp.road.distances:
            g.km[a.source, a.target] = a.km
            g.km.setdefault((a.target, a.source), a.km)
        g.farm_arcs = {(i, j) for (i, j) in g.km if i in farms and j in farms and i != j}
        # Liaisons hub-ferme manquantes : vol d'oiseau × détour
        for f in farms:
            for a, b in ((HUB_ID, f), (f, HUB_ID)):
                if (a, b) not in g.km:
                    g.km[a, b] = math.dist(g.pos[a], g.pos[b]) * inp.road.detour_factor
        return g

    for i in nodes:
        for j in nodes:
            if i != j:
                g.km[i, j] = math.dist(g.pos[i], g.pos[j]) * inp.road.detour_factor

    k = inp.road.neighbours
    if k is None or k >= len(farms) - 1:
        g.farm_arcs = {(i, j) for i in farms for j in farms if i != j}
    else:
        # k plus proches voisins, rendu symétrique
        arcs = set()
        for i in farms:
            near = sorted((j for j in farms if j != i), key=lambda j: g.km[i, j])[:k]
            for j in near:
                arcs.add((i, j))
                arcs.add((j, i))
        g.farm_arcs = arcs
    return g
