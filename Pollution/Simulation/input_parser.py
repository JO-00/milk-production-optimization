from typing import List, Optional

from Pollution.Helpers.logger import print_state_snapshot
from Pollution.Schema.net_structs import NetState, PetriNet


def prompt_user_decision(
    net: PetriNet,
    state: NetState,
    choices: List[str],
    step: int,
    allow_simplex: bool = False,
) -> Optional[str]:
    print()
    print("current state : ")
    print_state_snapshot(net, state, step)
    print("Available transitions:")
    for idx, t_id in enumerate(choices, start=1):
        trans = net.transitions[t_id]
        print(
            f"  [{idx}] {t_id} ({trans.label}) | milk={trans.n_input_milk}, "
            f"energy={trans.energy_for_batch():g}"
        )
    if allow_simplex:
        print("  [s] Delegate step to Simplex policy")
    print("  [f] Forward in time / step over")

    while True:
        raw = input("Select transition number, 's', or 'f': " if allow_simplex else "Select transition number or 'f': ").strip().lower()
        if allow_simplex and raw in ("s", "simplex", "simplex"):
            return "SIMPLEX"
        if raw in ("f", "forward", "over"):
            return None
        if raw.isdigit():
            pos = int(raw) - 1
            if 0 <= pos < len(choices):
                return choices[pos]
        print("Invalid selection. Try again.")