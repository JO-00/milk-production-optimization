from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field

from Pollution.Schema.net_structs import AffineEnergy
from Pollution.Schema.defaults import USER_CONFIG_DICT


class TransitionCostSpec(BaseModel):
    n_input_milk: int = Field(ge=1, description="Required input milk tokens")
    energy_cost: float = Field(ge=0.0, description="Base or nominal energy cost")
    f_k: Optional[AffineEnergy] = Field(
        default=None,
        description="Optional batch energy curve f(k) = c0 + c1 * k",
    )

    def effective_energy(self, batch_k: Optional[int] = None) -> float:
        k = self.n_input_milk if batch_k is None else batch_k
        if self.f_k is not None:
            return self.f_k.eval(k)
        return self.energy_cost


class SinkCapacities(BaseModel):
    wastewater: int = Field(ge=0)
    direct_discharge: int = Field(ge=0)
    animal_feed_diversion: int = Field(ge=0)
    land_agronomic_application: int = Field(ge=0)
    industrial_fat_recovery: int = Field(ge=0)


class InitialInputs(BaseModel):
    wasted_milk: int = Field(ge=0)
    energy_reserve: float = Field(ge=0.0)


class CostsConfig(BaseModel):
    volume_reduction: TransitionCostSpec
    animal_feed_prep: TransitionCostSpec
    land_app: TransitionCostSpec
    fat_recovery: TransitionCostSpec

class SinkWeights(BaseModel):
    industrial_fat: float 
    animal_feed: float 
    land_applied: float 
    wastewater: float
    direct_discharge: float
    wasted_milk : float
    concentrated_waste : float
  

class MilkWasteConfig(BaseModel):
    inputs: InitialInputs
    costs: CostsConfig
    capacities: SinkCapacities
    sink_weights : SinkWeights




def load_config_from_dict(raw_config: dict = USER_CONFIG_DICT) -> MilkWasteConfig:
    """Reads directly from the provided dictionary with no fallback values."""
    return MilkWasteConfig.model_validate(raw_config)