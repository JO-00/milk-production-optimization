from __future__ import annotations

from typing import Optional
import json

from .input_parser import prompt_user_decision
from Pollution.Schema.net_structs import NetState, PetriNet
from Pollution.Helpers.logger import print_final_summary, print_state_snapshot
from Pollution.Operate.simplexe_policy import simplex_policy
from Pollution.Helpers.utils import fire_transition, get_available_transitions
from Pollution.Schema.defaults import USER_CONFIG_DICT
from Pollution.Config.config_models import SinkWeights



from typing import Optional



def run_simulation(
    net: PetriNet,
    state: NetState,
    mode: str,
    max_steps: int = 50,
    sink_weights: SinkWeights = SinkWeights(**USER_CONFIG_DICT["sink_weights"]),
) -> None:
    print(f"=== DAIRY WASTE DAG/PETRI NET ({mode.upper()}) ===")
    step = 0
    print_state_snapshot(net, state, step)

    while step < max_steps:
        choices = get_available_transitions(net, state)
        if not choices:
            print()
            print("No further transitions available (inputs exhausted, energy depleted, or sinks full).")
            break

        if mode in ("simulation", "hybrid"):
            chosen = prompt_user_decision(
                net,
                state,
                choices,
                step=step,
                allow_simplex=(mode == "hybrid"),
            )
            if chosen is None:
                print()
                print("Skipped step.")
                step += 1
                print_state_snapshot(net, state, step)
                continue
            if chosen == "SIMPLEX":
                chosen = simplex_policy(net, state, choices, sink_weights.model_dump())
                if chosen is None:
                    print()
                    print("Simplex policy found no further beneficial transitions.")
                    break
        elif mode == "simplex":
            chosen = simplex_policy(net, state, choices, sink_weights.model_dump())
            if chosen is None:
                print()
                print("Simplex policy found no further beneficial transitions.")
                break
        else:
            chosen = choices[0]

        batch_size: Optional[int] = None
        if chosen == "fat_recovery" and mode in ("simulation", "hybrid"):
            trans = net.transitions[chosen]
            raw_k = input(f"Batch size k for fat_recovery (default {trans.n_input_milk}): ").strip()
            if raw_k.isdigit() and int(raw_k) >= 1:
                candidate_k = int(raw_k)
                if state.can_fire(net, chosen, batch_size=candidate_k):
                    batch_size = candidate_k
                else:
                    print(f"Batch size k={candidate_k} not fireable; using default k={trans.n_input_milk}.")

        fired = fire_transition(net, state, chosen, batch_size=batch_size)
        if not fired:
            print(f"Transition '{chosen}' could not fire.")
            break

        step += 1
        used_k = batch_size if batch_size is not None else net.transitions[chosen].n_input_milk
        print(
            f"  -> Fired '{chosen}' (k={used_k}, "
            f"energy={net.transitions[chosen].energy_for_batch(used_k):g})"
        )
        print_state_snapshot(net, state, step)

    print_final_summary(net, state)