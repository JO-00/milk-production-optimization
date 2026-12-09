from typing import Any, Dict, List, Optional
from MilkProduction.Schema import (
    ControlMode,
    NetState,
    TimedPetriNet,
    can_fire,
    defaults,
    get_transition_token_age,
)
from MilkProduction.Operate.scheduled_transitions import fire_transition, step_until_decision
from MilkProduction.Operate.simplexe_policy import simplex_policy


class SimulationEngine:
    """Headless state machine for the Dairy Petri Net (used by both CLI and FastAPI)."""

    def __init__(
        self,
        net: TimedPetriNet,
        state: NetState,
        mode: str = "simplex",
        end_time: float = 15.0,
        client_rewards: Optional[Dict[str, float]] = None,
    ) -> None:
        self.net = net
        self.state = state
        self.mode = mode
        self.end_time = end_time
        self.client_rewards = client_rewards or defaults.CLIENT_REWARDS
        self.skip_pause = False
        self.is_finished = False
        self.awaiting_user = False

    def get_snapshot(self) -> Dict[str, Any]:
        """Returns a JSON-serializable snapshot of tokens, clocks, and valid choices."""
        clocks = {}
        for t_id, trans in self.net.transitions.items():
            if trans.control == ControlMode.AUTONOMOUS and can_fire(self.net, self.state, t_id):
                clocks[t_id] = {
                    "age": round(get_transition_token_age(self.net, self.state, t_id), 2),
                    "deadline": trans.time_interval[1],
                }

        choices = []
        if not self.is_finished:
            for t_id in self.state.get_available_decisions(self.net):
                choices.append({"id": t_id, "name": self.net.transitions[t_id].name})

        return {
            "global_time": round(self.state.global_time, 2),
            "is_finished": self.is_finished,
            "awaiting_user": self.awaiting_user,
            "tokens": {pid: self.state.count(pid) for pid in self.net.places},
            "capacities": {pid: p.capacity for pid, p in self.net.places.items()},
            "clocks": clocks,
            "available_decisions": choices,
        }

    def advance(self) -> List[Dict[str, Any]]:
        """
        Advances the simulation until it either:
        - Reaches `end_time` (`is_finished = True`), OR
        - Needs a manual user decision in `simulation` or `hybrid` mode (`awaiting_user = True`).
        Returns a list of structured events that occurred during this advance.
        """
        events: List[Dict[str, Any]] = []

        while self.state.global_time < self.end_time and not self.is_finished:
            prev_time = self.state.global_time
            reason, fired_id = step_until_decision(
                self.net, self.state, max_time=self.end_time, skip_decision_pause=self.skip_pause
            )
            self.skip_pause = False

            if self.state.global_time > prev_time:
                events.append({
                    "type": "CLOCK_JUMP",
                    "from_time": prev_time,
                    "to_time": self.state.global_time,
                    "dt": self.state.global_time - prev_time,
                })

            if reason == "TIME_REACHED":
                self.is_finished = True
                self.awaiting_user = False
                events.append({"type": "TIME_REACHED", "time": self.state.global_time})
                break

            elif reason == "AUTO_FIRED":
                events.append({
                    "type": "AUTO_FIRED",
                    "time": self.state.global_time,
                    "transition_id": fired_id,
                    "transition_name": self.net.transitions[fired_id].name,
                    "snapshot": self.get_snapshot(),
                })

            elif reason == "DECISION_READY":
                choices = self.state.get_available_decisions(self.net)

                if self.mode == "simplex":
                    chosen = simplex_policy(self.net, self.state, choices, self.client_rewards)
                    events.append(self._execute_choice(chosen, source="SIMPLEX"))
                else:
                    # Pause and ask the user (CLI prompt or HTTP POST /step)
                    self.awaiting_user = True
                    events.append({
                        "type": "DECISION_REQUIRED",
                        "time": self.state.global_time,
                        "snapshot": self.get_snapshot(),
                    })
                    break

        return events

    def submit_action(self, action: Optional[str]) -> List[Dict[str, Any]]:
        """
        Processes a user decision (`transition_id`, `None`/"WAIT", or `"SIMPLEX"` in hybrid mode)
        and immediately advances until the next pause or end of simulation.
        """
        if self.is_finished:
            raise ValueError("Simulation has already ended.")

        choices = self.state.get_available_decisions(self.net)
        events: List[Dict[str, Any]] = []
        self.awaiting_user = False

        if self.mode == "hybrid" and action == "SIMPLEX":
            chosen = simplex_policy(self.net, self.state, choices, self.client_rewards)
            events.append(self._execute_choice(chosen, source="HYBRID_SIMPLEX"))
        elif action in (None, "WAIT"):
            events.append(self._execute_choice(None, source="USER"))
        else:
            if action not in choices:
                raise ValueError(f"Invalid or disabled transition '{action}'. Valid choices: {choices}")
            events.append(self._execute_choice(action, source="USER"))

        # Continue running autonomous transitions until the next decision or end_time
        events.extend(self.advance())
        return events

    def _execute_choice(self, chosen: Optional[str], source: str) -> Dict[str, Any]:
        if chosen is not None:
            trans_name = self.net.transitions[chosen].name
            fire_transition(self.net, self.state, chosen)
            return {
                "type": "ACTION_FIRED",
                "source": source,
                "time": self.state.global_time,
                "transition_id": chosen,
                "transition_name": trans_name,
                "snapshot": self.get_snapshot(),
            }
        else:
            self.skip_pause = True
            return {
                "type": "WAIT",
                "source": source,
                "time": self.state.global_time,
            }
