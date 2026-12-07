import json
from pathlib import Path
from typing import TypedDict


class Configs(TypedDict):
    initial_energy_tokens: int
    initial_milk_income_tokens: int
    capacities: dict[str, int]


def load_config(path: str | Path = "config.json") -> Configs:
    """Load and validate the config file into a Configs dict."""
    with open(path, "r", encoding="utf-8") as f:
        raw = json.load(f)

    if not isinstance(raw, dict):
        raise ValueError("Config root must be a JSON object.")

    raw_caps = raw.get("capacities", {})
    if not isinstance(raw_caps, dict):
        raise ValueError("'capacities' must be a JSON object.")

    capacities: dict[str, int] = {}
    for place_id, cap in raw_caps.items():
        if not isinstance(cap, int) or isinstance(cap, bool) or cap < 0:
            raise ValueError(f"Invalid capacity for '{place_id}': {cap!r}")
        capacities[str(place_id)] = cap

    return {
        "initial_energy_tokens": int(raw["initial_energy_tokens"]),
        "initial_milk_income_tokens": int(raw["initial_milk_income_tokens"]),
        "capacities": capacities,
    }