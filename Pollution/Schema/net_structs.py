from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional
from pydantic import BaseModel, Field, PrivateAttr, model_validator


class ArcKind(str, Enum):
    NORMAL = "normal"
    INHIBITOR = "inhibitor"


class AffineEnergy(BaseModel):
    """Affine batch energy function: f(k) = c0 + c1 * k."""
    c0: float = Field(ge=0.0, description="Fixed startup/batch energy cost")
    c1: float = Field(ge=0.0, description="Per-unit milk energy cost")

    def eval(self, k: int) -> float:
        if k <= 0:
            return 0.0
        return self.c0 + self.c1 * k


class Place(BaseModel):
    id: str
    label: str = ""
    capacity: Optional[int] = Field(default=None, ge=0)
    is_energy: bool = False
    is_sink: bool = False


class Transition(BaseModel):
    id: str
    label: str = ""
    n_input_milk: int = Field(ge=1)
    energy_cost: float = Field(ge=0.0)
    f_k: Optional[AffineEnergy] = None
    output_milk_ratio: float = Field(default=1.0, ge=0.0)

    def energy_for_batch(self, batch_size: Optional[int] = None) -> float:
        k = self.n_input_milk if batch_size is None else batch_size
        if self.f_k is not None:
            return self.f_k.eval(k)
        return self.energy_cost


class Arc(BaseModel):
    source_id: str
    target_id: str
    weight: int = Field(ge=1)
    kind: ArcKind = ArcKind.NORMAL


class PetriNet(BaseModel):
    places: Dict[str, Place] = Field(default_factory=dict)
    transitions: Dict[str, Transition] = Field(default_factory=dict)
    arcs: List[Arc] = Field(default_factory=list)

    _incoming: Dict[str, List[Arc]] = PrivateAttr(default_factory=dict)
    _outgoing: Dict[str, List[Arc]] = PrivateAttr(default_factory=dict)

    @model_validator(mode="after")
    def _index_arcs(self) -> "PetriNet":
        self._incoming = {t_id: [] for t_id in self.transitions}
        self._outgoing = {t_id: [] for t_id in self.transitions}
        for arc in self.arcs:
            if arc.target_id in self._incoming:
                self._incoming[arc.target_id].append(arc)
            if arc.source_id in self._outgoing:
                self._outgoing[arc.source_id].append(arc)
        return self

    def add_place(self, place: Place) -> None:
        self.places[place.id] = place

    def add_transition(self, transition: Transition) -> None:
        self.transitions[transition.id] = transition
        self._incoming.setdefault(transition.id, [])
        self._outgoing.setdefault(transition.id, [])

    def add_arc(self, arc: Arc) -> None:
        self.arcs.append(arc)
        if arc.target_id in self._incoming:
            self._incoming[arc.target_id].append(arc)
        if arc.source_id in self._outgoing:
            self._outgoing[arc.source_id].append(arc)

    def incoming_arcs(self, transition_id: str) -> List[Arc]:
        return self._incoming.get(transition_id, [])

    def outgoing_arcs(self, transition_id: str) -> List[Arc]:
        return self._outgoing.get(transition_id, [])


class NetState(BaseModel):
    tokens: Dict[str, float] = Field(default_factory=dict)

    def count(self, place_id: str) -> float:
        return self.tokens.get(place_id, 0.0)

    def set_tokens(self, place_id: str, amount: float) -> None:
        self.tokens[place_id] = max(0.0, amount)

    def add_tokens(self, place_id: str, delta: float) -> None:
        self.tokens[place_id] = max(0.0, self.count(place_id) + delta)

    def has_sink_room(self, net: PetriNet, transition_id: str) -> bool:
        """Lookahead check: True if at least one downstream place has remaining capacity."""
        out_arcs = net.outgoing_arcs(transition_id)
        if not out_arcs:
            return True
        for arc in out_arcs:
            target = net.places.get(arc.target_id)
            if target is None:
                continue
            if target.capacity is None:
                return True
            if self.count(target.id) < target.capacity:
                return True
        return False

    def can_fire(
        self,
        net: PetriNet,
        transition_id: str,
        batch_size: Optional[int] = None,
        check_downstream_room: bool = True,
    ) -> bool:
        trans = net.transitions.get(transition_id)
        if trans is None:
            return False

        k = trans.n_input_milk if batch_size is None else batch_size
        needed_energy = trans.energy_for_batch(k)

        if "energy_reserve" in net.places:
            if self.count("energy_reserve") < needed_energy:
                return False

        for arc in net.incoming_arcs(transition_id):
            if arc.source_id == "energy_reserve":
                continue
            req = k if (arc.source_id == "wasted_milk" and batch_size is not None) else arc.weight
            current = self.count(arc.source_id)
            if arc.kind == ArcKind.NORMAL and current < req:
                return False
            if arc.kind == ArcKind.INHIBITOR and current >= req:
                return False

        for arc in net.outgoing_arcs(transition_id):
            target = net.places.get(arc.target_id)
            if target and target.capacity is not None:
                if self.count(target.id) + arc.weight > target.capacity:
                    return False

        if check_downstream_room and not self.has_sink_room(net, transition_id):
            return False

        return True