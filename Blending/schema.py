"""
schema.py : contrat de données du module Mélange (PL).

Ce fichier définit UNIQUEMENT la forme des données (entrée et sortie).
Il ne lit aucun fichier, ne contient aucun modèle Gurobi et n'affiche rien.
Tous les autres fichiers du module (loader, model, solver, api, scenarios)
et les autres modules du projet s'appuient sur ces classes.

Les noms des champs sont en anglais pour rester identiques au JSON échangé
avec le frontend.

Dépendance : pydantic >= 2   (pip install pydantic)
"""

from __future__ import annotations

import warnings
from typing import Literal, Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

# Classes de fraîcheur du lait, alignées sur le README du dépôt :
#   P1 = 0-3 h, P2 = 3-6 h, P3 = 6-10 h
AgeClass = Literal["P1", "P2", "P3"]
ALL_AGE_CLASSES: tuple[str, ...] = ("P1", "P2", "P3")


class _Strict(BaseModel):
    """Base commune : refuse les champs inconnus (détecte les fautes de frappe
    dans un JSON ou un CSV, par exemple 'availible_l')."""

    model_config = ConfigDict(extra="forbid")


# ---------------------------------------------------------------------------
# ENTRÉE
# ---------------------------------------------------------------------------


class Source(_Strict):
    """Une source de lait : une ferme, avec sa classe de fraîcheur.

    Une même ferme peut apparaître plusieurs fois avec des classes d'âge
    différentes (ex. 'ferme_A_P1' et 'ferme_A_P2').
    """

    id: str = Field(min_length=1)
    available_l: float = Field(ge=0, description="Volume disponible (litres)")
    cost: float = Field(ge=0, description="Coût du lait (D par litre)")
    fat: float = Field(ge=0, le=100, description="Matière grasse (%)")
    protein: float = Field(ge=0, le=100, description="Protéines (%)")
    age_class: AgeClass


class Product(_Strict):
    """Un produit à fabriquer (bouteille, raïb, lait à fromage...)."""

    id: str = Field(min_length=1)
    demand_l: float = Field(ge=0, description="Demande à satisfaire (litres)")
    fat_min: float = Field(default=0.0, ge=0, le=100)
    fat_max: float = Field(default=100.0, ge=0, le=100)
    protein_min: float = Field(default=0.0, ge=0, le=100)
    allowed_age: list[AgeClass] = Field(
        default_factory=lambda: list(ALL_AGE_CLASSES),
        description="Classes de fraîcheur acceptées pour ce produit",
    )

    @field_validator("allowed_age", mode="before")
    @classmethod
    def _parse_allowed_age(cls, value):
        """Accepte aussi une chaîne de CSV : 'P1|P2' ou 'P1,P2'."""
        if isinstance(value, str):
            parts = value.replace("|", ",").split(",")
            return [p.strip() for p in parts if p.strip()]
        return value

    @model_validator(mode="after")
    def _check_ranges(self) -> "Product":
        if self.fat_min > self.fat_max:
            raise ValueError(
                f"Produit '{self.id}' : fat_min ({self.fat_min}) "
                f"> fat_max ({self.fat_max})"
            )
        if not self.allowed_age:
            raise ValueError(
                f"Produit '{self.id}' : allowed_age ne doit pas être vide"
            )
        return self

    def accepts(self, source: Source) -> bool:
        """Vrai si la fraîcheur de la source convient à ce produit (A_ij)."""
        return source.age_class in self.allowed_age


class Params(_Strict):
    """Paramètres globaux du modèle."""

    shortage_penalty: float = Field(
        default=5.0,
        gt=0,
        description="Pénalité M par litre de demande non satisfaite (D/L)",
    )


class BlendingInput(_Strict):
    """Entrée complète du module Mélange."""

    sources: list[Source] = Field(min_length=1)
    products: list[Product] = Field(min_length=1)
    params: Params = Field(default_factory=Params)

    @model_validator(mode="after")
    def _check_consistency(self) -> "BlendingInput":
        # Identifiants uniques (sinon les dictionnaires du modèle s'écrasent)
        for label, items in (("sources", self.sources), ("products", self.products)):
            ids = [item.id for item in items]
            duplicates = sorted({i for i in ids if ids.count(i) > 1})
            if duplicates:
                raise ValueError(f"Identifiants dupliqués dans {label} : {duplicates}")

        # Pénalité trop faible : le solveur préférerait laisser la demande
        # non satisfaite plutôt que d'acheter du lait.
        max_cost = max(s.cost for s in self.sources)
        if self.params.shortage_penalty <= max_cost:
            warnings.warn(
                f"shortage_penalty ({self.params.shortage_penalty}) <= coût max "
                f"du lait ({max_cost}) : le modèle peut préférer le manque à "
                "l'achat. Augmentez la pénalité.",
                stacklevel=2,
            )
        return self


# ---------------------------------------------------------------------------
# SORTIE
# ---------------------------------------------------------------------------


class AllocationLine(_Strict):
    """Litres de la source `source` affectés au produit `product` (x_ij)."""

    source: str
    product: str
    liters: float = Field(ge=0)


class ProductQuality(_Strict):
    """Qualité du mélange obtenu pour un produit.

    Les valeurs sont None si aucun litre n'a été affecté au produit
    (une moyenne n'aurait alors pas de sens).
    """

    fat: Optional[float] = None
    protein: Optional[float] = None


SolveStatus = Literal["optimal", "infeasible", "unbounded", "error"]


class BlendingOutput(_Strict):
    """Sortie complète du module Mélange."""

    status: SolveStatus
    message: Optional[str] = Field(
        default=None, description="Détail en cas de statut différent de 'optimal'"
    )
    total_cost: Optional[float] = Field(
        default=None,
        description="Coût d'achat du lait (D), SANS la pénalité de manque",
    )
    objective_value: Optional[float] = Field(
        default=None,
        description="Valeur de l'objectif Gurobi (coût d'achat + pénalités)",
    )
    allocation: list[AllocationLine] = Field(default_factory=list)
    blend_quality: dict[str, ProductQuality] = Field(default_factory=dict)
    shortage: dict[str, float] = Field(
        default_factory=dict, description="Litres non satisfaits par produit (s_j)"
    )
    shadow_prices: dict[str, float] = Field(
        default_factory=dict,
        description="Prix dual de la contrainte de disponibilité de chaque source "
        "(variation de l'objectif pour un litre de plus)",
    )

    # -- Aides pour les autres modules ------------------------------------

    def liters_by_product(self) -> dict[str, float]:
        """Litres totaux affectés à chaque produit.

        C'est ce que le module de production lit pour connaître le lait
        disponible par ligne (bouteille, raïb, fromage).
        """
        totals: dict[str, float] = {}
        for line in self.allocation:
            totals[line.product] = totals.get(line.product, 0.0) + line.liters
        return totals

    def liters_by_source(self) -> dict[str, float]:
        """Litres totaux prélevés sur chaque source."""
        totals: dict[str, float] = {}
        for line in self.allocation:
            totals[line.source] = totals.get(line.source, 0.0) + line.liters
        return totals

    @property
    def is_optimal(self) -> bool:
        return self.status == "optimal"
