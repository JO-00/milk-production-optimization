from typing import Dict, Literal, Optional
from uuid import uuid4
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from MilkProduction.Schema import NetState, build_milk_net
from MilkProduction.Simulation.engine import SimulationEngine
from MilkProduction.Utils.config_loader import load_config

app = FastAPI(title="Dairy Petri Net API")
SESSIONS: Dict[str, SimulationEngine] = {}


class CreateSimRequest(BaseModel):
    mode: Literal["simplex", "simulation", "hybrid"] = "simplex"
    end_time: Optional[float] = None
    initial_milk: Optional[int] = None
    initial_energy: Optional[int] = None
    client_rewards: Optional[Dict[str, float]] = None


class StepRequest(BaseModel):
    action: Optional[str] = None  # transition_id, "WAIT", or "SIMPLEX" (in hybrid mode)


@app.post("/simulations")
def create_simulation(req: CreateSimRequest):
    cfg = load_config()
    milk = req.initial_milk if req.initial_milk is not None else cfg["initial_milk_income_tokens"]
    energy = req.initial_energy if req.initial_energy is not None else cfg["initial_energy_tokens"]
    end_time = req.end_time if req.end_time is not None else cfg.get("simulation_end_time", 15.0)
    rewards = req.client_rewards or cfg["client_rewards"]

    try:
        net = build_milk_net(
            initial_milk_supply=milk,
            initial_energy_supply=energy,
            capacities=cfg["capacities"],
            aging_hours=cfg["aging_hours"],
            energy_costs=cfg["energy_costs"],
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    state = NetState()
    state.add_tokens("P1", milk, timestamp=0.0)
    state.add_tokens("ENERGY", energy, timestamp=0.0)

    engine = SimulationEngine(net, state, mode=req.mode, end_time=end_time, client_rewards=rewards)
    initial_events = engine.advance()

    session_id = str(uuid4())
    SESSIONS[session_id] = engine

    return {
        "session_id": session_id,
        "events": initial_events,
        "state": engine.get_snapshot(),
    }


@app.get("/simulations/{session_id}")
def get_simulation(session_id: str):
    engine = SESSIONS.get(session_id)
    if not engine:
        raise HTTPException(status_code=404, detail="Simulation session not found.")
    return {"session_id": session_id, "state": engine.get_snapshot()}


@app.post("/simulations/{session_id}/step")
def step_simulation(session_id: str, req: StepRequest):
    engine = SESSIONS.get(session_id)
    if not engine:
        raise HTTPException(status_code=404, detail="Simulation session not found.")

    try:
        events = engine.submit_action(req.action)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "session_id": session_id,
        "events": events,
        "state": engine.get_snapshot(),
    }


@app.get("/simulations/{session_id}/topology")
def get_topology(session_id: str):
    engine = SESSIONS.get(session_id)
    if not engine:
        raise HTTPException(status_code=404, detail="Simulation session not found.")

    net = engine.net
    places = [{"id": pid, "name": p.name, "capacity": p.capacity} for pid, p in net.places.items()]
    transitions = [
        {
            "id": tid,
            "name": t.name,
            "control": t.control.name,
            "time_interval": [t.time_interval[0], None if t.time_interval[1] == float("inf") else t.time_interval[1]],
        }
        for tid, t in net.transitions.items()
    ]
    arcs = []
    for tid in net.transitions:
        for arc in net._in_arcs[tid]:
            arcs.append({"source": arc.source_id, "target": tid, "weight": arc.weight, "type": arc.arc_type.name})
        for arc in net._out_arcs[tid]:
            arcs.append({"source": tid, "target": arc.target_id, "weight": arc.weight, "type": arc.arc_type.name})

    return {"places": places, "transitions": transitions, "arcs": arcs}
