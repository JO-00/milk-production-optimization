import json
from pathlib import Path
from typing import TypedDict

DEFAULT_CONFIG_PATH = Path(__file__).parent / "config.json"


class Configs(TypedDict):
    simulation_end_time: float
    initial_energy_tokens: int
    initial_milk_income_tokens: int
    capacities: dict[str, int]
    aging_hours: dict[str, float]
    energy_costs: dict[str, int]
    client_rewards : dict[str,float]


def _validate_int_map(raw_map: object, name: str, min_val: int = 0) -> dict[str, int]:
    if not isinstance(raw_map, dict):
        raise ValueError(f"'{name}' must be a JSON object.")
    result: dict[str, int] = {}
    for key, val in raw_map.items():
        if not isinstance(val, int) or isinstance(val, bool) or val < min_val:
            raise ValueError(f"Invalid value in '{name}' for '{key}': {val!r}")
        result[str(key)] = val
    return result


def _validate_float_map(raw_map: object, name: str, min_val: float = 0.0) -> dict[str, float]:
    if not isinstance(raw_map, dict):
        raise ValueError(f"'{name}' must be a JSON object.")
    result: dict[str, float] = {}
    for key, val in raw_map.items():
        if not isinstance(val, (int, float)) or isinstance(val, bool) or val < min_val:
            raise ValueError(f"Invalid value in '{name}' for '{key}': {val!r}")
        result[str(key)] = float(val)
    return result


def load_config(path: str | Path = DEFAULT_CONFIG_PATH) -> Configs:
    """Load and validate the config file into a Configs dict."""
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    if not isinstance(raw, dict):
        raise ValueError("Config root must be a JSON object.")

    return {
        "simulation_end_time": float(raw.get("simulation_end_time", 15.0)),
        "initial_energy_tokens": int(raw["initial_energy_tokens"]),
        "initial_milk_income_tokens": int(raw["initial_milk_income_tokens"]),
        "capacities": _validate_int_map(raw.get("capacities", {}), "capacities", min_val=0),
        "aging_hours": _validate_float_map(raw.get("aging_hours", {}), "aging_hours", min_val=0.1),
        "energy_costs": _validate_int_map(raw.get("energy_costs", {}), "energy_costs", min_val=0),
        "client_rewards" : raw.get("client_rewards", {})
    }
