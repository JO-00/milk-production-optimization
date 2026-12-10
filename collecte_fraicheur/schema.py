"""Contrat JSON du module Collecte fraîcheur : CollectionInput / CollectionOutput.

Unités : km, heures décimales (5.5 ou "05:30"), litres, DT. Champs en anglais comme les
modules mélange et énergie.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .config import load_settings

HUB_ID = "HUB"
AgeClass = Literal["P1", "P2", "P3", "P4"]   # P4 = lait gâché (même code que la production)


def parse_hour(value):
    """'05:30' -> 5.5 ; 5.5 -> 5.5 ; None -> None."""
    if value is None or value == "":
        return None
    if isinstance(value, str):
        v = value.strip().lower().replace("h", ":")
        if ":" in v:
            hh, mm = (v.split(":") + ["0"])[:2]
            return int(hh) + (int(mm or 0) / 60)
        return float(v.replace(",", "."))
    return float(value)


def format_hour(h: Optional[float]) -> str:
    if h is None:
        return "-"
    total = int(round(h * 60))
    return f"{total // 60:02d}:{total % 60:02d}"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---------- Entrée ----------

class Farm(_Strict):
    id: str = Field(..., min_length=1, description="Identifiant de la ferme (ex. F03)")
    name: str = ""
    x: float = Field(..., description="Position est-ouest par rapport au hub (km)")
    y: float = Field(..., description="Position nord-sud par rapport au hub (km)")
    litres: float = Field(..., gt=0, description="Lait prêt à collecter a_i (L)")
    ready_time: float = Field(..., ge=0, le=24, description="Fin de la traite r_i : le lait commence à vieillir")
    latest_pickup: Optional[float] = Field(None, ge=0, le=24, description="Collecte au plus tard l_i (optionnel)")
    purchase_price: Optional[float] = Field(None, ge=0, description="Prix payé à l'éleveur (DT/L). Vide = prix par défaut")
    fat: float = Field(3.6, ge=0, le=100, description="Matière grasse (%), transmise au mélange")
    protein: float = Field(3.2, ge=0, le=100, description="Protéines (%), transmises au mélange")

    @field_validator("ready_time", "latest_pickup", mode="before")
    @classmethod
    def _parse_hours(cls, v):
        return parse_hour(v)

    @model_validator(mode="after")
    def _window(self):
        if self.id.upper() == HUB_ID:
            raise ValueError("L'identifiant 'HUB' est réservé au hub.")
        if self.latest_pickup is not None and self.latest_pickup < self.ready_time:
            raise ValueError(f"Ferme {self.id} : latest_pickup avant ready_time.")
        return self


class Hub(_Strict):
    x: float = 0.0
    y: float = 0.0
    open_time: float = Field(4.5, ge=0, le=24, description="Départ des camions au plus tôt")
    close_time: float = Field(14.0, ge=0, le=24, description="Fermeture de la réception H : retour obligatoire avant")
    unload_min: float = Field(20, ge=0, description="Durée du déchargement au hub (min)")

    @field_validator("open_time", "close_time", mode="before")
    @classmethod
    def _parse_hours(cls, v):
        return parse_hour(v)

    @model_validator(mode="after")
    def _order(self):
        if self.close_time <= self.open_time:
            raise ValueError("close_time doit être après open_time.")
        return self


class Fleet(_Strict):
    trucks: int = Field(4, ge=0, le=12, description="Camions disponibles K")
    capacity_l: float = Field(10000, gt=0, description="Capacité d'une citerne Q (L)")
    speed_kmh: float = Field(45, gt=0, description="Vitesse moyenne hors bouchons")
    fuel_l_per_100km: float = Field(35, ge=0, description="Consommation du camion")
    fuel_price: float = Field(2.2, ge=0, description="Prix du gasoil (DT/L)")
    maintenance_per_km: float = Field(0.12, ge=0, description="Entretien, pneus (DT/km)")
    driver_per_hour: float = Field(12, ge=0, description="Coût horaire chauffeur (DT/h)")
    fixed_cost: float = Field(60, ge=0, description="Coût fixe F d'un camion utilisé dans la journée (DT)")
    service_fixed_min: float = Field(10, ge=0, description="Branchement, contrôle, hygiène à chaque ferme (min)")
    pump_l_per_min: float = Field(500, gt=0, description="Débit de la pompe de la citerne (L/min)")
    max_trips: int = Field(2, ge=1, le=2, description="Tournées par camion dans la journée : 1, ou 2 (repasse au hub pour vider)")

    @property
    def cost_per_km(self) -> float:
        return self.fuel_l_per_100km / 100 * self.fuel_price + self.maintenance_per_km


class RoadArc(_Strict):
    source: str
    target: str
    km: float = Field(..., ge=0)


class TrafficWindow(_Strict):
    start: float = Field(..., ge=0, le=24)
    end: float = Field(..., ge=0, le=24)
    factor: float = Field(..., gt=0, description="Multiplie les temps de trajet (1.4 = +40 %)")

    @field_validator("start", "end", mode="before")
    @classmethod
    def _parse_hours(cls, v):
        return parse_hour(v)


class Road(_Strict):
    detour_factor: float = Field(1.3, ge=1, description="Route réelle / vol d'oiseau")
    neighbours: Optional[int] = Field(
        8, ge=2, description="Routes vers les k fermes les plus proches seulement. None = graphe complet")
    distances: Optional[list[RoadArc]] = Field(
        None, description="Distances réelles (optionnel). Si donné, seuls ces arcs existent (avec leur sens inverse)")
    traffic: list[TrafficWindow] = Field(
        default_factory=lambda: [TrafficWindow(start=7.0, end=9.0, factor=1.35)],
        description="Bouchons : périodes où les trajets sont plus longs")

    planning_traffic: Literal["moyen", "prudent", "aucun"] = Field(
        "moyen", description="Trafic supposé par le plan du matin : moyen sur la journée, "
                             "prudent (pire bouchon) ou aucun")

    def factor_at(self, t: float) -> float:
        f = 1.0
        for w in self.traffic:
            if w.start <= t < w.end:
                f = max(f, w.factor)
        return f

    def planning_factor(self, start: float, end: float) -> float:
        """Facteur de trafic constant que le solveur utilise pour un plan couvrant [start, end]."""
        if self.planning_traffic == "aucun" or end <= start:
            return 1.0
        if self.planning_traffic == "prudent":
            return max([1.0] + [w.factor for w in self.traffic if w.end > start and w.start < end])
        steps = 200
        return sum(self.factor_at(start + (end - start) * (k + 0.5) / steps) for k in range(steps)) / steps


class MilkPrices(_Strict):
    P1: float = Field(1.30, ge=0, description="Valeur d'un litre arrivé en classe P1 (DT/L)")
    P2: float = Field(1.10, ge=0, description="Valeur d'un litre arrivé en classe P2 (DT/L)")
    P3: float = Field(0.85, ge=0, description="Valeur d'un litre arrivé en classe P3 (DT/L)")
    purchase_price: float = Field(0.85, ge=0, description="Prix payé à l'éleveur par défaut (DT/L)")
    uncollected_penalty: float = Field(0.30, ge=0, description="Pénalité λ par litre laissé à la ferme (contrat, pollution)")
    spoiled_disposal: float = Field(0.05, ge=0, description="Coût d'élimination d'un litre arrivé gâché (DT/L)")

    def value(self, cls: str) -> float:
        return {"P1": self.P1, "P2": self.P2, "P3": self.P3}.get(cls, -self.spoiled_disposal)


class Freshness(_Strict):
    P1_max_h: float = Field(default_factory=lambda: load_settings()["freshness_h"]["P1"], gt=0)
    P2_max_h: float = Field(default_factory=lambda: load_settings()["freshness_h"]["P2"], gt=0)
    P3_max_h: float = Field(default_factory=lambda: load_settings()["freshness_h"]["P3"], gt=0)
    safety_margin_min: float = Field(
        15, ge=0, le=60, description="Le plan vise chaque seuil moins cette marge ; le classement réel utilise les vrais seuils")

    @model_validator(mode="after")
    def _order(self):
        if not (self.P1_max_h < self.P2_max_h < self.P3_max_h):
            raise ValueError("Il faut P1_max_h < P2_max_h < P3_max_h.")
        return self

    def classes(self) -> list[tuple[str, float]]:
        return [("P1", self.P1_max_h), ("P2", self.P2_max_h), ("P3", self.P3_max_h)]

    def planning_classes(self) -> list[tuple[str, float]]:
        """Seuils vus par le modèle : vrais seuils moins la marge de sécurité."""
        m = self.safety_margin_min / 60
        return [(c, max(0.05, u - m)) for c, u in self.classes()]

    def classify(self, age_h: float) -> str:
        for c, umax in self.classes():
            if age_h <= umax + 1e-6:
                return c
        return "P4"


class SolverParams(_Strict):
    objective: Literal["profit", "distance"] = Field(
        "profit", description="profit = valeur de la fraîcheur ; distance = approche classique "
                              "(collecter le plus de lait possible au moindre kilométrage)")
    time_limit: float = Field(20, gt=0, le=300, description="Temps max de calcul (s)")
    mip_gap: float = Field(0.01, ge=0, le=1)


class Integration(_Strict):
    litres_per_token: float = Field(default_factory=lambda: load_settings()["litres_per_token"], gt=0,
                                    description="Conversion litres -> jetons (production, pollution)")
    cooling_kwh_per_litre: float = Field(default_factory=lambda: load_settings()["cooling_kwh_per_litre"], ge=0,
                                         description="Énergie de refroidissement au hub par litre reçu")


class CollectionInput(_Strict):
    farms: list[Farm] = Field(..., min_length=1)
    hub: Hub = Field(default_factory=Hub)
    fleet: Fleet = Field(default_factory=Fleet)
    road: Road = Field(default_factory=Road)
    prices: MilkPrices = Field(default_factory=MilkPrices)
    freshness: Freshness = Field(default_factory=Freshness)
    solver: SolverParams = Field(default_factory=SolverParams)
    integration: Integration = Field(default_factory=Integration)

    @model_validator(mode="after")
    def _check(self):
        ids = [f.id for f in self.farms]
        dup = sorted({i for i in ids if ids.count(i) > 1})
        if dup:
            raise ValueError(f"Identifiants de fermes en double : {dup}")
        if self.road.distances is not None:
            known = set(ids) | {HUB_ID}
            bad = sorted({n for a in self.road.distances for n in (a.source, a.target) if n not in known})
            if bad:
                raise ValueError(f"Distances : nœuds inconnus {bad} (utiliser les id des fermes et 'HUB').")
        return self

    def farm(self, fid: str) -> Farm:
        return next(f for f in self.farms if f.id == fid)

    def purchase(self, f: Farm) -> float:
        return self.prices.purchase_price if f.purchase_price is None else f.purchase_price


# ---------- Sortie ----------

class Stop(_Strict):
    farm: str
    trip: int = Field(1, description="Numéro de la tournée du camion (1, 2, ...)")
    arrival: float
    pickup: float = Field(..., description="Début du pompage = max(arrivée, fin de traite)")
    departure: float
    litres: float
    load_after: float


class Route(_Strict):
    truck: int
    path: list[str] = Field(..., description="HUB -> fermes -> HUB")
    stops: list[Stop]
    departure: float
    hub_returns: list[float] = Field(default_factory=list, description="Heure d'arrivée au hub de chaque tournée")
    return_time: float
    km: float
    hours: float
    litres: float
    cost: float = Field(..., description="Carburant + entretien + chauffeur + coût fixe (DT)")


class FarmResult(_Strict):
    farm: str
    collected: bool
    litres: float
    truck: Optional[int] = None
    pickup: Optional[float] = None
    arrival_hub: Optional[float] = None
    age_h: Optional[float] = Field(None, description="Âge du lait à l'arrivée au hub (h)")
    age_class: Optional[AgeClass] = None
    value: float = Field(0.0, description="Valeur du lait à l'arrivée moins prix d'achat (DT)")


class Kpis(_Strict):
    profit: float
    milk_value: float = Field(..., description="Σ valeur des litres livrés selon leur classe")
    purchase_cost: float
    fuel_cost: float
    maintenance_cost: float
    driver_cost: float
    fixed_cost: float
    uncollected_penalty: float
    disposal_cost: float
    total_km: float
    trucks_used: int
    litres_total: float
    litres_collected: float
    litres_by_class: dict[str, float]
    litres_left: float = Field(..., description="Laissé ou gâté à la ferme")
    collection_rate: float
    fresh_share: float = Field(..., description="Part des litres livrés en P1")
    avg_age_h: Optional[float]
    transport_cost_per_litre: Optional[float]


class IntegrationOutput(_Strict):
    litres_per_token: float
    blending_sources: list[dict] = Field(..., description="Format Source du module mélange (une ligne par ferme × classe)")
    production: dict = Field(..., description="Jetons par classe ; initial_milk = jetons P1 (ce que l'API production accepte)")
    pollution: dict = Field(..., description="wasted_milk (jetons) = lait laissé, gâté ou refusé")
    energy: dict = Field(..., description="Besoin de froid au hub par heure (kWh), à ajouter au besoin du module énergie")


class CollectionOutput(_Strict):
    status: Literal["optimal", "feasible", "infeasible", "error"]
    message: str = ""
    optimal: bool = False
    gap: Optional[float] = None
    objective: Optional[float] = None
    solve_time_s: float = 0.0
    model_size: dict = Field(default_factory=dict)
    kpis: Optional[Kpis] = None
    routes: list[Route] = Field(default_factory=list)
    farms: list[FarmResult] = Field(default_factory=list)
    integration: Optional[IntegrationOutput] = None
