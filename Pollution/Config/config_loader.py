from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Optional, Tuple, Union

from Pollution.Config.config_models import MilkWasteConfig, USER_CONFIG_DICT, load_config_from_dict
from Pollution.Schema.net_structs import (
    Arc,
    NetState,
    PetriNet,
    Place,
    Transition,
)


from pathlib import Path
from typing import Dict, Optional, Tuple, Union
import json

from Pollution.Config.config_models import MilkWasteConfig, USER_CONFIG_DICT, load_config_from_dict
from Pollution.Schema.net_structs import Arc, NetState, PetriNet, Place, Transition

BASE_DIR = Path(__file__).resolve().parent.parent


def _resolve_config_path(config_path: Union[str, Path]) -> Path:
    path = Path(config_path)
    if path.is_absolute():
        return path
    return BASE_DIR / path


def load_config(config_path: Optional[Union[str, Path]] = None) -> MilkWasteConfig:
    """Loads config directly from a JSON file or USER_CONFIG_DICT with no fallback defaults."""
    if config_path is None:
        return load_config_from_dict(USER_CONFIG_DICT)

    resolved = _resolve_config_path(config_path)
    with resolved.open("r", encoding="utf-8") as f:
        raw_data: Dict[str, object] = json.load(f)

    return MilkWasteConfig.model_validate(raw_data)


def build_net_and_state(config: MilkWasteConfig) -> Tuple[PetriNet, NetState]:
    """Builds the v1 DAG/Petri net and initial token state directly from MilkWasteConfig."""
    caps = config.capacities
    costs = config.costs

    net = PetriNet(
        places={
            "wasted_milk": Place(id="wasted_milk", label="Wasted Milk"),
            "energy_reserve": Place(id="energy_reserve", label="Energy Reserve", is_energy=True),
            "concentrated_waste": Place(id="concentrated_waste", label="Concentrated Waste"),
            "animal_feed": Place(
                id="animal_feed",
                label="Animal Feed",
                capacity=caps.animal_feed_diversion,
                is_sink=True,
            ),
            "land_applied": Place(
                id="land_applied",
                label="Land Application Spreading",
                capacity=caps.land_agronomic_application,
                is_sink=True,
            ),
            "industrial_fat": Place(
                id="industrial_fat",
                label="Industrial Fat Recovery",
                capacity=caps.industrial_fat_recovery,
                is_sink=True,
            ),
            "wastewater": Place(
                id="wastewater",
                label="Wastewater",
                capacity=caps.wastewater,
                is_sink=True,
            ),
            "direct_discharge": Place(
                id="direct_discharge",
                label="Direct Discharge",
                capacity=caps.direct_discharge,
                is_sink=True,
            ),
        },
        transitions={
            "volume_reduction": Transition(
                id="volume_reduction",
                label="Volume Reduction Treatment",
                n_input_milk=costs.volume_reduction.n_input_milk,
                energy_cost=costs.volume_reduction.energy_cost,
                f_k=costs.volume_reduction.f_k,
                output_milk_ratio=0.5,
            ),
            "animal_feed_prep": Transition(
                id="animal_feed_prep",
                label="Animal Feed Prep",
                n_input_milk=costs.animal_feed_prep.n_input_milk,
                energy_cost=costs.animal_feed_prep.energy_cost,
                f_k=costs.animal_feed_prep.f_k,
            ),
            "land_app": Transition(
                id="land_app",
                label="Land Application",
                n_input_milk=costs.land_app.n_input_milk,
                energy_cost=costs.land_app.energy_cost,
                f_k=costs.land_app.f_k,
            ),
            "fat_recovery": Transition(
                id="fat_recovery",
                label="Fat Recovery",
                n_input_milk=costs.fat_recovery.n_input_milk,
                energy_cost=costs.fat_recovery.energy_cost,
                f_k=costs.fat_recovery.f_k,
            ),
            "direct_liquid_route": Transition(
                id="direct_liquid_route",
                label="Unlabeled Liquid Route",
                n_input_milk=1,
                energy_cost=0.0,
            ),
            "concentrated_to_wastewater": Transition(
                id="concentrated_to_wastewater",
                label="Concentrated -> Wastewater",
                n_input_milk=1,
                energy_cost=0.0,
            ),
            "concentrated_to_discharge": Transition(
                id="concentrated_to_discharge",
                label="Concentrated -> Direct Discharge",
                n_input_milk=1,
                energy_cost=0.0,
            ),
        },
        arcs=[
            Arc(
                source_id="wasted_milk",
                target_id="volume_reduction",
                weight=costs.volume_reduction.n_input_milk,
            ),
            Arc(
                source_id="energy_reserve",
                target_id="volume_reduction",
                weight=max(1, int(costs.volume_reduction.energy_cost))
                if costs.volume_reduction.energy_cost > 0
                else 1,
            ),
            Arc(source_id="volume_reduction", target_id="concentrated_waste", weight=1),
            Arc(source_id="concentrated_waste", target_id="concentrated_to_wastewater", weight=1),
            Arc(source_id="concentrated_to_wastewater", target_id="wastewater", weight=1),
            Arc(source_id="concentrated_waste", target_id="concentrated_to_discharge", weight=1),
            Arc(source_id="concentrated_to_discharge", target_id="direct_discharge", weight=1),
            Arc(
                source_id="wasted_milk",
                target_id="animal_feed_prep",
                weight=costs.animal_feed_prep.n_input_milk,
            ),
            Arc(
                source_id="energy_reserve",
                target_id="animal_feed_prep",
                weight=max(1, int(costs.animal_feed_prep.energy_cost))
                if costs.animal_feed_prep.energy_cost > 0
                else 1,
            ),
            Arc(source_id="animal_feed_prep", target_id="animal_feed", weight=1),
            Arc(
                source_id="wasted_milk",
                target_id="land_app",
                weight=costs.land_app.n_input_milk,
            ),
            Arc(
                source_id="energy_reserve",
                target_id="land_app",
                weight=max(1, int(costs.land_app.energy_cost))
                if costs.land_app.energy_cost > 0
                else 1,
            ),
            Arc(source_id="land_app", target_id="land_applied", weight=1),
            Arc(
                source_id="wasted_milk",
                target_id="fat_recovery",
                weight=costs.fat_recovery.n_input_milk,
            ),
            Arc(
                source_id="energy_reserve",
                target_id="fat_recovery",
                weight=max(1, int(costs.fat_recovery.effective_energy())),
            ),
            Arc(source_id="fat_recovery", target_id="industrial_fat", weight=1),
            Arc(source_id="wasted_milk", target_id="direct_liquid_route", weight=1),
            Arc(source_id="direct_liquid_route", target_id="wastewater", weight=1),
            Arc(source_id="direct_liquid_route", target_id="direct_discharge", weight=1),
        ],
    )

    state = NetState(
        tokens={
            "wasted_milk": float(config.inputs.wasted_milk),
            "energy_reserve": float(config.inputs.energy_reserve),
            "concentrated_waste": 0.0,
            "animal_feed": 0.0,
            "land_applied": 0.0,
            "industrial_fat": 0.0,
            "wastewater": 0.0,
            "direct_discharge": 0.0,
        }
    )
    return net, state


def parse_config(
    config_path: Optional[Union[str, Path]] = None,
) -> Tuple[MilkWasteConfig, PetriNet, NetState]:
    """Validates config straight from JSON/dict and builds (config, net, state)."""
    cfg = load_config(config_path)
    net, state = build_net_and_state(cfg)
    return cfg, net, state


if __name__ == "__main__":
    cfg, net, state = parse_config("config.json")
    print("Loaded config inputs:", cfg.inputs.model_dump())
    print("Sink weights:", cfg.sink_weights.model_dump())
    print("Fat recovery f(k=3):", cfg.costs.fat_recovery.effective_energy(3))
    print("Places count:", len(net.places), "Transitions count:", len(net.transitions))
    print("Can fire animal_feed_prep:", state.can_fire(net, "animal_feed_prep"))
    print("Can fire fat_recovery (k=3):", state.can_fire(net, "fat_recovery", batch_size=3))