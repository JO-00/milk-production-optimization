"""
scenarios.py : analyse de scénarios pour le module Mélange.

Un scénario modifie l'entrée (baisse d'approvisionnement, hausse des prix,
hausse de la demande, panne d'une source), relance le solveur et se compare à
la situation de base. C'est ce que demande le cahier des charges (« modifier
certains paramètres pour comparer différents scénarios »).

Utilisation :
    from modules.blending.scenarios import Scenario, compare, default_scenarios

    scenarios = default_scenarios(inp)                       # 4 scénarios prêts
    scenarios.append(Scenario(name="Ferme B -50 %", supply_factor={"ferme_B_P1": 0.5}))
    comparison = compare(inp, scenarios)
    comparison.table()                 # liste de dictionnaires (pour la page)
    comparison.to_dataframe()          # tableau pandas (st.dataframe, export CSV)

Conventions pour les dictionnaires de facteurs :
    - la clé est l'identifiant d'une source (ou d'un produit pour la demande) ;
    - la clé spéciale "*" désigne toutes les sources (ou tous les produits) ;
    - une clé précise l'emporte sur "*" ;
    - un facteur est un multiplicateur : 0.7 = -30 %, 1.15 = +15 %.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

try:  # exécution comme package (modules.blending.scenarios)
    from .schema import BlendingInput, BlendingOutput, Params
    from .solver import solve
except ImportError:  # exécution à plat (dossier simple)
    from schema import BlendingInput, BlendingOutput, Params
    from solver import solve

ALL = "*"
BASE_NAME = "Situation de base"


class ScenarioError(ValueError):
    """Scénario invalide (identifiant inconnu, noms dupliqués, ...)."""


# ---------------------------------------------------------------------------
# Définition d'un scénario
# ---------------------------------------------------------------------------


class Scenario(BaseModel):
    """Modifications à appliquer à la situation de base."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    description: Optional[str] = None
    supply_factor: dict[str, float] = Field(
        default_factory=dict, description="Multiplicateur du volume disponible par source"
    )
    cost_factor: dict[str, float] = Field(
        default_factory=dict, description="Multiplicateur du coût du lait par source"
    )
    demand_factor: dict[str, float] = Field(
        default_factory=dict, description="Multiplicateur de la demande par produit"
    )
    outages: list[str] = Field(
        default_factory=list, description="Sources en panne (volume disponible = 0)"
    )
    shortage_penalty: Optional[float] = Field(default=None, gt=0)

    @field_validator("supply_factor", "cost_factor", "demand_factor")
    @classmethod
    def _non_negative(cls, factors: dict[str, float]) -> dict[str, float]:
        for key, value in factors.items():
            if value < 0:
                raise ValueError(f"Le facteur de '{key}' ne peut pas être négatif ({value})")
        return factors


def _factor(factors: dict[str, float], key: str) -> float:
    """Facteur pour `key` : la clé précise l'emporte sur '*', sinon 1.0."""
    if key in factors:
        return factors[key]
    return factors.get(ALL, 1.0)


def apply_scenario(inp: BlendingInput, scenario: Scenario) -> BlendingInput:
    """Renvoie une NOUVELLE entrée modifiée ; l'entrée de base n'est pas touchée."""
    source_ids = {s.id for s in inp.sources}
    product_ids = {p.id for p in inp.products}

    problems = []
    for label, keys, valid in (
        ("supply_factor", scenario.supply_factor, source_ids),
        ("cost_factor", scenario.cost_factor, source_ids),
        ("outages", scenario.outages, source_ids),
        ("demand_factor", scenario.demand_factor, product_ids),
    ):
        unknown = sorted(k for k in keys if k != ALL and k not in valid)
        if unknown:
            problems.append(f"{label} : identifiant(s) inconnu(s) {unknown} (valides : {sorted(valid)})")
    if problems:
        raise ScenarioError(f"Scénario '{scenario.name}' : " + " ; ".join(problems))

    new = inp.model_copy(deep=True)
    for src in new.sources:
        src.available_l *= _factor(scenario.supply_factor, src.id)
        src.cost *= _factor(scenario.cost_factor, src.id)
        if src.id in scenario.outages:
            src.available_l = 0.0
    for prod in new.products:
        prod.demand_l *= _factor(scenario.demand_factor, prod.id)
    if scenario.shortage_penalty is not None:
        new.params = Params(shortage_penalty=scenario.shortage_penalty)
    return new


# ---------------------------------------------------------------------------
# Résultats et comparaison
# ---------------------------------------------------------------------------


class ScenarioResult(BaseModel):
    """Résultat d'un scénario, avec les indicateurs (KPI) utiles à la page."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: Optional[str] = None
    status: Literal["optimal", "infeasible", "unbounded", "error"]
    total_cost: Optional[float] = None  # coût d'achat du lait (D)
    objective_value: Optional[float] = None  # achat + pénalités
    demand_l: float  # demande totale du scénario (L)
    shortage_l: Optional[float] = None  # litres non satisfaits
    served_l: Optional[float] = None  # litres livrés
    service_rate: Optional[float] = None  # % de la demande satisfaite
    cost_per_l: Optional[float] = None  # D par litre livré
    delta_cost: Optional[float] = None  # écart de coût vs situation de base
    delta_cost_pct: Optional[float] = None
    delta_shortage_l: Optional[float] = None
    output: BlendingOutput  # sortie complète (allocation, qualité, prix duaux)

    def to_row(self) -> dict:
        """Ligne de tableau (sans la sortie détaillée)."""
        return self.model_dump(exclude={"output"})


class ScenarioComparison(BaseModel):
    """Situation de base + scénarios, prêts à être affichés."""

    model_config = ConfigDict(extra="forbid")

    results: list[ScenarioResult]

    @property
    def base(self) -> ScenarioResult:
        return self.results[0]

    def table(self) -> list[dict]:
        """Une ligne par scénario (la base en premier)."""
        return [r.to_row() for r in self.results]

    def to_dataframe(self):
        """Même tableau sous forme de DataFrame pandas (affichage, export CSV)."""
        import pandas as pd

        return pd.DataFrame(self.table())


def _result(name: str, description: Optional[str], inp: BlendingInput,
            output: BlendingOutput) -> ScenarioResult:
    demand = sum(p.demand_l for p in inp.products)
    result = ScenarioResult(
        name=name, description=description, status=output.status,
        demand_l=round(demand, 6), output=output,
    )
    if output.is_optimal:
        shortage = sum(output.shortage.values())
        served = demand - shortage
        result.total_cost = output.total_cost
        result.objective_value = output.objective_value
        result.shortage_l = round(shortage, 6)
        result.served_l = round(served, 6)
        result.service_rate = round(100 * served / demand, 2) if demand > 0 else 100.0
        result.cost_per_l = round(output.total_cost / served, 4) if served > 0 else None
    return result


def run_scenario(inp: BlendingInput, scenario: Scenario) -> ScenarioResult:
    """Applique un scénario et le résout (sans comparaison)."""
    modified = apply_scenario(inp, scenario)
    return _result(scenario.name, scenario.description, modified, solve(modified))


def compare(inp: BlendingInput, scenarios: list[Scenario]) -> ScenarioComparison:
    """Résout la situation de base puis chaque scénario, et calcule les écarts."""
    names = [BASE_NAME] + [s.name for s in scenarios]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ScenarioError(f"Noms de scénarios dupliqués : {duplicates}")

    base = _result(BASE_NAME, "Données sans modification", inp, solve(inp))
    results = [base]
    for scenario in scenarios:
        result = run_scenario(inp, scenario)
        if base.total_cost is not None and result.total_cost is not None:
            result.delta_cost = round(result.total_cost - base.total_cost, 4)
            if base.total_cost > 0:
                result.delta_cost_pct = round(100 * result.delta_cost / base.total_cost, 2)
            result.delta_shortage_l = round(result.shortage_l - base.shortage_l, 6)
        results.append(result)
    return ScenarioComparison(results=results)


# ---------------------------------------------------------------------------
# Scénarios prêts à l'emploi
# ---------------------------------------------------------------------------


def default_scenarios(inp: BlendingInput) -> list[Scenario]:
    """Les quatre scénarios types du README, adaptés aux données chargées."""
    biggest = max(inp.sources, key=lambda s: s.available_l)
    return [
        Scenario(
            name=f"Baisse d'approvisionnement ({biggest.id} -30 %)",
            description="La plus grosse source livre 30 % de lait en moins.",
            supply_factor={biggest.id: 0.7},
        ),
        Scenario(
            name="Hausse du prix du lait (+15 %)",
            description="Le coût de toutes les sources augmente de 15 %.",
            cost_factor={ALL: 1.15},
        ),
        Scenario(
            name="Hausse de la demande (+20 %)",
            description="La demande de tous les produits augmente de 20 %.",
            demand_factor={ALL: 1.2},
        ),
        Scenario(
            name=f"Panne de {biggest.id}",
            description="La plus grosse source est indisponible.",
            outages=[biggest.id],
        ),
    ]


def make_sweep(kind: Literal["supply", "cost", "demand"], factors: list[float],
               target: str = ALL) -> list[Scenario]:
    """Série de scénarios pour tracer une courbe (ex. coût selon la baisse
    d'approvisionnement). `target` = identifiant ou '*' (tous)."""
    field = {"supply": "supply_factor", "cost": "cost_factor", "demand": "demand_factor"}[kind]
    label = {"supply": "Approvisionnement", "cost": "Coût", "demand": "Demande"}[kind]
    where = "tous" if target == ALL else target
    return [
        Scenario(name=f"{label} ×{f:g} ({where})", **{field: {target: f}})
        for f in factors
    ]
