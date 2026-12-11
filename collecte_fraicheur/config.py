"""Réglages lus une fois : seuils P1/P2/P3 (repris de MilkProduction/Utils/config.json
s'il existe) et conversion litres -> jetons (config.json).
"""
import json
from functools import lru_cache
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.json"
PRODUCTION_CONFIG = HERE.parent / "MilkProduction" / "Utils" / "config.json"


@lru_cache(maxsize=1)
def load_settings() -> dict:
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)

    thresholds = dict(cfg.get("seuils_fraicheur_h", {"P1": 3.0, "P2": 6.0, "P3": 10.0}))
    source = "collecte_fraicheur/config.json"
    if cfg.get("lire_seuils_du_module_production", True) and PRODUCTION_CONFIG.exists():
        try:
            with open(PRODUCTION_CONFIG, encoding="utf-8") as f:
                aging = json.load(f).get("aging_hours", {})
            p1 = float(aging["P1_to_P2"])
            p2 = p1 + float(aging["P2_to_P3"])
            p3 = p2 + float(aging["P3_to_P4"])
            thresholds = {"P1": p1, "P2": p2, "P3": p3}
            source = "MilkProduction/Utils/config.json (aging_hours)"
        except (KeyError, ValueError, json.JSONDecodeError):
            pass  # on garde les valeurs de config.json

    return {
        "litres_per_token": float(cfg.get("litres_par_jeton", 1000)),
        "cooling_kwh_per_litre": float(cfg.get("kwh_froid_par_litre", 0.02)),
        "freshness_h": thresholds,
        "freshness_source": source,
    }
