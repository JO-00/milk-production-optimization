import argparse
from MilkProduction.Schema import (
    NetState,
    build_milk_net,
)
from MilkProduction.Utils.config_loader import load_config
from MilkProduction.Simulation.run import run_simulation




def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Dairy Petri Net in Simplex, Simulation, or Hybrid mode.")
    parser.add_argument(
        "-m", "--mode",
        choices=["simplex", "simulation", "hybrid"],
        help="Execution mode: 'simplex' (automated), 'simulation' (manual), or 'hybrid' (manual with simplex fallback).",
        required= True
    )
    parser.add_argument(
        "-t", "--time",
        type=float,
        default=15.0,
        help="End time of the simulation in hours (default: 15.0)."
    )
    args = parser.parse_args()

    cfg = load_config()
    try:

        net = build_milk_net(
            initial_milk_supply=cfg["initial_milk_income_tokens"],
            initial_energy_supply=cfg["initial_energy_tokens"],
            capacities=cfg["capacities"],
            aging_hours=cfg["aging_hours"],
            energy_costs=cfg["energy_costs"],
        )
    except Exception as e:
        print(e)
        exit()
    state = NetState()
    state.add_tokens("P1", cfg["initial_milk_income_tokens"], timestamp=0.0)
    state.add_tokens("ENERGY", cfg["initial_energy_tokens"], timestamp=0.0)

    run_simulation(net, state, mode=args.mode, end_time=args.time, client_rewards = cfg["client_rewards"])


if __name__ == "__main__":
    main()
