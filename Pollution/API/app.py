from __future__ import annotations

from typing import Dict, List, Literal, Optional

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from Pollution.Config.config_loader import build_net_and_state, load_config
from Pollution.Config.config_models import MilkWasteConfig, SinkWeights
from Pollution.Helpers.utils import fire_transition, get_available_transitions
from Pollution.Operate.simplexe_policy import simplex_policy, solve_optimal_plan
from Pollution.Schema.net_structs import NetState, PetriNet

app = FastAPI(
    title="Dairy Waste Petri Net API",
    version="1.0.0",
    description="Decision-driven Petri net simulation and MILP/Simplex policy endpoints.",
)


class InitRequest(BaseModel):
    config: Optional[MilkWasteConfig] = None
    config_path: Optional[str] = None


class StateRequest(BaseModel):
    tokens: Dict[str, float] = Field(..., description="Current marking per place_id")
    config: Optional[MilkWasteConfig] = None
    config_path: Optional[str] = None


class StepRequest(StateRequest):
    transition_id: str
    batch_size: Optional[int] = Field(default=None, ge=1)
    chosen_target_id: Optional[str] = None


class PlanRequest(StateRequest):
    sink_weights: Optional[SinkWeights] = None
    choices: Optional[List[str]] = None


class AutoRunRequest(StateRequest):
    mode: Literal["auto", "simplex"] = "simplex"
    max_steps: int = Field(default=50, ge=1, le=500)
    sink_weights: Optional[SinkWeights] = None


def _resolve_config(
    config: Optional[MilkWasteConfig] = None,
    config_path: Optional[str] = None,
) -> MilkWasteConfig:
    if config is not None:
        return config
    return load_config(config_path)


def _hydrate_net_and_state(
    tokens: Dict[str, float],
    config: Optional[MilkWasteConfig] = None,
    config_path: Optional[str] = None,
) -> tuple[MilkWasteConfig, PetriNet, NetState]:
    cfg = _resolve_config(config=config, config_path=config_path)
    net, _ = build_net_and_state(cfg)
    state = NetState(
        tokens={pid: float(tokens.get(pid, 0.0)) for pid in net.places}
    )
    return cfg, net, state


def _serialize_net_summary(net: PetriNet, state: NetState) -> dict:
    return {
        "tokens": dict(state.tokens),
        "capacities": {
            pid: place.capacity
            for pid, place in net.places.items()
            if place.capacity is not None
        },
        "available_transitions": get_available_transitions(net, state),
    }


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


# Ajouté à l'intégration : structure du réseau pour dessiner le graphe dans le front
# (même format que GET /simulations/{id}/topology du module MilkProduction).
@app.get("/sim/topology")
def get_topology(config_path: Optional[str] = None) -> dict:
    cfg = _resolve_config(config=None, config_path=config_path)
    net, _ = build_net_and_state(cfg)
    return {
        "places": [
            {"id": pid, "name": p.label or pid, "capacity": p.capacity,
             "is_energy": p.is_energy, "is_sink": p.is_sink}
            for pid, p in net.places.items()
        ],
        "transitions": [
            {"id": tid, "name": t.label or tid, "control": "CONTROLLABLE",
             "energy_cost": t.energy_cost}
            for tid, t in net.transitions.items()
        ],
        "arcs": [
            {"source": a.source_id, "target": a.target_id, "weight": a.weight, "type": a.kind.value}
            for a in net.arcs
        ],
    }


@app.post("/sim/init")
def init_simulation(req: Optional[InitRequest] = None) -> dict:
    cfg = _resolve_config(
        config=req.config if req else None,
        config_path=req.config_path if req else None,
    )
    net, state = build_net_and_state(cfg)
    return {
        "config": cfg.model_dump(),
        **_serialize_net_summary(net, state),
    }


@app.post("/sim/step")
def step_simulation(req: StepRequest) -> dict:
    _, net, state = _hydrate_net_and_state(
        tokens=req.tokens,
        config=req.config,
        config_path=req.config_path,
    )

    if req.transition_id not in net.transitions:
        raise HTTPException(
            status_code=404,
            detail=f"Unknown transition '{req.transition_id}'.",
        )

    fired = fire_transition(
        net,
        state,
        req.transition_id,
        batch_size=req.batch_size,
        chosen_target_id=req.chosen_target_id,
    )
    if not fired:
        raise HTTPException(
            status_code=409,
            detail=f"Transition '{req.transition_id}' cannot fire from the current state.",
        )

    trans = net.transitions[req.transition_id]
    used_k = req.batch_size if req.batch_size is not None else trans.n_input_milk

    return {
        "fired": True,
        "transition_id": req.transition_id,
        "batch_size": used_k,
        "energy_cost": trans.energy_for_batch(used_k),
        **_serialize_net_summary(net, state),
    }


@app.post("/sim/plan")
def plan_simulation(req: PlanRequest) -> dict:
    cfg, net, state = _hydrate_net_and_state(
        tokens=req.tokens,
        config=req.config,
        config_path=req.config_path,
    )
    weights_dict = (req.sink_weights or cfg.sink_weights).model_dump()
    choices = (
        req.choices
        if req.choices is not None
        else get_available_transitions(net, state)
    )

    plan = solve_optimal_plan(net, state, sink_weights=weights_dict)
    recommended_transition = simplex_policy(
        net,
        state,
        choices,
        sink_weights=weights_dict,
    )

    return {
        "optimal_plan": plan,
        "recommended_transition": recommended_transition,
        "available_transitions": choices,
    }


@app.post("/sim/run-auto")
def run_auto_simulation(req: AutoRunRequest) -> dict:
    cfg, net, state = _hydrate_net_and_state(
        tokens=req.tokens,
        config=req.config,
        config_path=req.config_path,
    )
    weights_dict = (req.sink_weights or cfg.sink_weights).model_dump()
    history: List[dict] = []
    stop_reason = "max_steps_reached"

    for step_idx in range(1, req.max_steps + 1):
        choices = get_available_transitions(net, state)
        if not choices:
            stop_reason = "no_available_transitions"
            break

        if req.mode == "simplex":
            chosen = simplex_policy(net, state, choices, sink_weights=weights_dict)
            if chosen is None:
                stop_reason = "simplex_no_beneficial_transition"
                break
        else:
            chosen = choices[0]

        fired = fire_transition(net, state, chosen)
        if not fired:
            stop_reason = f"transition_failed:{chosen}"
            break

        history.append(
            {
                "step": step_idx,
                "transition_id": chosen,
                "tokens": dict(state.tokens),
            }
        )

    return {
        "mode": req.mode,
        "steps_executed": len(history),
        "stop_reason": stop_reason,
        "history": history,
        **_serialize_net_summary(net, state),
    }