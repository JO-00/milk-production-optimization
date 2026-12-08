from __future__ import annotations
from dataclasses import dataclass, field
from enum import Enum, auto
from typing import Dict, List, Optional, Tuple


class ControlMode(Enum):
    AUTONOMOUS = auto()    # Fires automatically when token age reaches delay
    CONTROLLABLE = auto()  # Fires only when an agent/user explicitly chooses to


class ArcType(Enum):
    NORMAL = auto()
    INHIBITOR = auto()
    READ = auto()


@dataclass(frozen=True)
class Place:
    id: str
    name: str = ""
    capacity: Optional[int] = None


@dataclass(frozen=True)
class Transition:
    id: str
    name: str = ""
    control: ControlMode = ControlMode.AUTONOMOUS
    time_interval: Tuple[float, float] = (0.0, float("inf"))
    priority: int = 0


@dataclass(frozen=True)
class Arc:
    source_id: str
    target_id: str
    weight: int = 1
    arc_type: ArcType = ArcType.NORMAL


class FiringError(Exception):
    """Raised when attempting to fire a transition whose preconditions are not met."""
    pass


@dataclass
class TimedPetriNet:
    places: Dict[str, Place] = field(default_factory=dict)
    transitions: Dict[str, Transition] = field(default_factory=dict)
    arcs: List[Arc] = field(default_factory=list)
    _in_arcs: Dict[str, List[Arc]] = field(default_factory=dict, repr=False)
    _out_arcs: Dict[str, List[Arc]] = field(default_factory=dict, repr=False)

    def add_place(self, place: Place) -> None:
        self.places[place.id] = place

    def add_transition(self, transition: Transition) -> None:
        self.transitions[transition.id] = transition
        self._in_arcs.setdefault(transition.id, [])
        self._out_arcs.setdefault(transition.id, [])

    def add_arc(self, arc: Arc) -> None:
        self.arcs.append(arc)
        if arc.target_id in self.transitions:
            self._in_arcs[arc.target_id].append(arc)
        elif arc.source_id in self.transitions:
            self._out_arcs[arc.source_id].append(arc)


@dataclass
class NetState:
    global_time: float = 0.0
    # Place ID -> sorted list of timestamps (when each token entered this place)
    marking: Dict[str, List[float]] = field(default_factory=dict)

    def count(self, place_id: str) -> int:
        return len(self.marking.get(place_id, []))

    def add_tokens(self, place_id: str, qty: int, timestamp: Optional[float] = None) -> None:
        ts = self.global_time if timestamp is None else timestamp
        bucket = self.marking.setdefault(place_id, [])
        bucket.extend([ts] * qty)
        bucket.sort()  # Keep oldest tokens at index 0 (FIFO)

    def get_available_decisions(self, net: TimedPetriNet) -> List[str]:
        available = []
        for t_id, trans in net.transitions.items():
            if trans.control == ControlMode.CONTROLLABLE and can_fire(net, self, t_id):
                # Check if oldest required tokens satisfy min_delay cooldown (if any)
                min_t, max_t = trans.time_interval
                if min_t <= 0.0 and max_t == float("inf"):
                    available.append(t_id)
                else:
                    age = get_transition_token_age(net, self, t_id)
                    if min_t <= age <= max_t:
                        available.append(t_id)
        return available


def can_fire(net: TimedPetriNet, state: NetState, t_id: str) -> bool:
    """Checks input token counts and output place capacities."""
    if t_id not in net.transitions:
        return False

    for arc in net._in_arcs[t_id]:
        current_tokens = state.count(arc.source_id)
        match arc.arc_type:
            case ArcType.NORMAL | ArcType.READ:
                if current_tokens < arc.weight:
                    return False
            case ArcType.INHIBITOR:
                if current_tokens >= arc.weight:
                    return False

    for arc in net._out_arcs[t_id]:
        place = net.places[arc.target_id]
        if place.capacity is not None:
            if state.count(arc.target_id) + arc.weight > place.capacity:
                return False

    return True


def get_transition_token_age(net: TimedPetriNet, state: NetState, t_id: str) -> float:
    """
    Returns how long all required input tokens have been ready together.
    For a weight-w arc, the w-th oldest token (index w - 1) determines when enough tokens accumulated.
    """
    ready_since = 0.0
    for arc in net._in_arcs[t_id]:
        if arc.arc_type in (ArcType.NORMAL, ArcType.READ):
            tokens = state.marking.get(arc.source_id, [])
            if len(tokens) < arc.weight:
                return 0.0
            # Tokens are sorted oldest-first; index (weight - 1) is when the batch completed
            batch_ready_ts = tokens[arc.weight - 1]
            if batch_ready_ts > ready_since:
                ready_since = batch_ready_ts
    return max(0.0, state.global_time - ready_since)
