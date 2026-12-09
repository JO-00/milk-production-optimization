from __future__ import annotations

import argparse

from Pollution.Config.config_loader import parse_config
from Pollution.Simulation import run_simulation



def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the simple, non-time-based Dairy Waste DAG/Petri Net."
    )
    parser.add_argument(
        "-m",
        "--mode",
        choices=["simulation", "auto", "simplex", "hybrid"],
        required= True,
        help="Execution mode: 'simulation' (interactive) or 'auto' (deterministic step-through).",
    )
    parser.add_argument(
        "-s",
        "--steps",
        type=int,
        default=50,
        help="Maximum number of transition steps (default: 50).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg, net, state = parse_config("config.json")
    run_simulation(net, state, mode=args.mode, max_steps=args.steps , sink_weights = cfg.sink_weights)


if __name__ == "__main__":
    main()