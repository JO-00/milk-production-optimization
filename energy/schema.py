"""Contrat JSON du module Énergie : EnergyInput / EnergyOutput.

Unités : énergie en kWh, prix en DT/kWh, une période = 1 heure.
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field, model_validator


# ---------- Entrée ----------

class HourData(BaseModel):
    hour: int = Field(..., ge=0, description="Numéro de l'heure (0 = minuit)")
    solar_kwh: float = Field(..., ge=0, description="Production solaire disponible S_t")
    demand_kwh: float = Field(..., ge=0, description="Besoin de l'usine d_t")
    grid_price: float = Field(..., ge=0, description="Prix du réseau p_t (DT/kWh)")


class BatteryParams(BaseModel):
    capacity_kwh: float = Field(..., ge=0, description="Capacité B")
    max_rate_kwh: float = Field(..., ge=0, description="Charge/décharge max par heure Cmax")
    efficiency: float = Field(0.95, gt=0, le=1, description="Rendement η (charge et décharge)")
    initial_kwh: float = Field(0, ge=0, description="Niveau initial b_0")

    @model_validator(mode="after")
    def check_initial(self):
        if self.initial_kwh > self.capacity_kwh:
            raise ValueError("initial_kwh ne peut pas dépasser capacity_kwh")
        return self


class EnergyParams(BaseModel):
    grid_max_kwh: Optional[float] = Field(
        None, ge=0, description="Puissance max achetable au réseau par heure (contrat). None = illimité")
    shortage_penalty: float = Field(
        10.0, ge=0, description="Pénalité M par kWh non fourni (garde le modèle réalisable)")


class EnergyInput(BaseModel):
    hours: list[HourData] = Field(..., min_length=1)
    battery: BatteryParams
    params: EnergyParams = EnergyParams()

    @model_validator(mode="after")
    def check_hours(self):
        hs = [h.hour for h in self.hours]
        if len(set(hs)) != len(hs):
            raise ValueError("Heures en double dans 'hours'")
        self.hours = sorted(self.hours, key=lambda h: h.hour)
        return self


# ---------- Sortie ----------

class HourResult(BaseModel):
    hour: int
    demand: float
    solar_available: float
    solar_used: float
    solar_curtailed: float
    grid: float
    charge: float
    discharge: float
    battery_level: float
    shortage: float
    marginal_cost: float  # prix dual de la contrainte de besoin (DT par kWh en plus)


class Kpis(BaseModel):
    total_demand_kwh: float
    total_grid_kwh: float
    total_solar_used_kwh: float
    solar_share: float           # part du besoin couverte par le solaire (direct ou via batterie)
    peak_grid_kwh: float
    total_shortage_kwh: float


class ShadowPrices(BaseModel):
    battery_capacity: float      # économie (DT) pour +1 kWh de capacité batterie
    battery_rate: float          # économie (DT) pour +1 kWh/h de vitesse de charge/décharge
    grid_limit: Optional[float]  # économie (DT) pour +1 kWh/h de contrat réseau (None si illimité)


class EnergyOutput(BaseModel):
    status: Literal["optimal", "infeasible", "error"]
    message: str = ""
    total_cost: float = 0.0
    grid_cost: float = 0.0
    shortage_cost: float = 0.0
    schedule: list[HourResult] = []
    kpis: Optional[Kpis] = None
    shadow_prices: Optional[ShadowPrices] = None
