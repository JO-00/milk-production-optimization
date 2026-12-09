# MilkProduction

## 1. What You Are Building (The Big Picture)

You are building an **interactive visual dashboard** for a factory simulation.

- **The Visual Canvas:** Think of it like a live flowchart or pipeline diagram (e.g., React Flow, Cytoscape, or custom SVG). **Circles (Places)** hold resources (Milk, Energy, Cheese, Client Deliveries), and **Boxes (Transitions)** are factory machines/actions connected by arrows.
- **The UX Goal:** Users shouldn't just read dry tables. When an action fires, we want to see tokens/badges **smoothly animate along the arrows** from one circle to the next (e.g., Milk + Energy moving into the "Bottle Milk" box, and a Bottle popping out into the "Cafés" circle), plus live countdown bars for timers.
- **Zero Math on Frontend:** The backend handles all rules, timers, and AI optimization. Your UI simply sends a JSON form to start, draws the nodes/numbers the server returns, and renders the clickable action buttons the server gives you.

---

## 2. The 3 Game Modes

Your setup form must let the user pick one of these three modes:

1. **`"simplex"` (Full AI Autopilot)**
   - The server solves the entire simulation from `t = 0` to `end_time` in one shot.
   - **UI behavior:** No manual buttons are needed. You receive the full list of events immediately—play them back step-by-step with a **Play/Pause/Speed timeline slider** so the user can watch the AI work.

2. **`"simulation"` (100% Manual Control)**
   - The simulation pauses every time a decision is possible (`awaiting_user: true`).
   - **UI behavior:** Show a clean action panel with buttons for the valid moves returned by the server, plus a **"Wait / Advance Clock"** button.

3. **`"hybrid"` (Manual + AI Assist)**
   - Identical to `"simulation"` mode, except the user gets an extra **"Let AI Decide This Step"** button (`"SIMPLEX"`). If the user gets stuck on a hard choice, they click that button to let the backend solver pick the best move for that turn, then resume manual control.

---

## 3. Step 1: The Setup Form (`POST /simulations`)

Show a clean configuration form before starting (or in a collapsible sidebar). **All fields except `mode` can be left blank to use server defaults.**

- **Endpoint:** `POST http://127.0.0.1:8000/simulations`

**Exact JSON Body the API expects:**

```json
{
  "mode": "hybrid",
  "initial_milk": 50,
  "initial_energy": 120,
  "end_time": 15.0,
  "client_rewards": {
    "CAFES": 3.5,
    "GROCERS": 60.0,
    "RESTAURANTS": 4.5,
    "BAKERIES": 2.5
  }
}
```

**Form Input Specifications:**

| Field | Type | Required | Notes |
|---|---|---|---|
| `mode` | Dropdown / Radio | ✅ Yes | `"simplex"` \| `"simulation"` \| `"hybrid"` |
| `initial_milk` | Integer | ❌ Optional | Starting fresh milk units (e.g., 50). Backend returns **HTTP 400** with a readable error if this exceeds tank capacity—display that alert in the UI. |
| `initial_energy` | Integer | ❌ Optional | Starting energy units (e.g., 120). |
| `end_time` | Float | ❌ Optional | Simulation duration in hours (default `15.0`). |
| `client_rewards` | Key-Value Numbers | ❌ Optional | Profit per delivery for `CAFES`, `GROCERS`, `RESTAURANTS`, `BAKERIES`. |

**What the API returns:**

```json
{
  "session_id": "9b1deb4d-3b7d-4bad-9bdd-2b0d7b3dcb6d",
  "events": [ ... ],
  "state": {
    "global_time": 0.0,
    "is_finished": false,
    "awaiting_user": true,
    "tokens": { "P1": 50, "ENERGY": 120, "CAFES": 0 },
    "capacities": { "P1": 50, "ENERGY": 150, "CAFES": 15 },
    "clocks": {
      "T_age_P1_P2": { "age": 0.0, "deadline": 3.0 }
    },
    "available_decisions": [
      { "id": "T_bottle_P1", "name": "Bottle Fresh Milk (P1 + 1E -> P5)" },
      { "id": "T_ferment_P1", "name": "Make Raib/Yogurt from P1 (P1 + 2E -> P6)" }
    ]
  }
}
```

---

## 4. Step 2: Drawing the Graph (`GET /simulations/{session_id}/topology`)

Call this **once** right after `POST /simulations` succeeds to build the nodes and arrows on your canvas:

- **Endpoint:** `GET http://127.0.0.1:8000/simulations/{session_id}/topology`

**Response:**

- **`places`:** `[{ "id": "P1", "name": "Milk < 3h (Fresh)", "capacity": 50 }, ...]` → Draw as **Circles** showing `tokens[id] / capacity`.
- **`transitions`:** `[{ "id": "T_bottle_P1", "name": "...", "control": "CONTROLLABLE" | "AUTONOMOUS" }]` → Draw as **Rectangles**. Style `AUTONOMOUS` boxes differently (e.g., dashed border with a clock icon, since they trigger automatically when timers expire).
- **`arcs`:** `[{ "source": "P1", "target": "T_bottle_P1", "weight": 1, "type": "NORMAL" }]` → Draw as **Arrows** labeled with `weight` (when `weight > 1`).

---

## 5. Step 3: Playing Turns (`POST /simulations/{session_id}/step`)

Whenever `state.awaiting_user === true` (in `"simulation"` or `"hybrid"` mode), render a clean **Action Dock** with:

1. One button per item in `state.available_decisions` (displaying `item.name`).
2. A **"Wait / Advance Clock"** button.
3. (Only when `mode === "hybrid"`) A highlighted **"AI Assist (Simplex)"** button.

- **Endpoint:** `POST http://127.0.0.1:8000/simulations/{session_id}/step`

**Exact JSON Body to send on button click:**

| User Action | JSON Body |
|---|---|
| Clicked a decision button | `{ "action": "T_bottle_P1" }` (the `id` from `available_decisions`) |
| Clicked Wait | `{ "action": "WAIT" }` |
| Clicked AI Assist (hybrid only) | `{ "action": "SIMPLEX" }` |

**Response:** Returns the exact same `{ "session_id", "events", "state" }` structure as Step 1.

---

## 6. How to Animate Entity Movement (`events` array)

Every API response includes an ordered `events` array describing everything that happened during that turn. **Queue these up sequentially** (e.g., 300ms–500ms per event) to drive smooth animations:

| Event Type | Payload | Animation Behavior |
|---|---|---|
| **`CLOCK_JUMP`** | `{ "from_time": 0.0, "to_time": 3.0, "dt": 3.0 }` | Smoothly increment the header clock (`0.0h → 3.0h`) and fill up any active timer bars (`state.clocks`). |
| **`AUTO_FIRED`** | `{ "transition_id": "T_age_P1_P2", "transition_name": "...", "snapshot": {...} }` | Pulse the autonomous transition box (**yellow** for aging, **red** if `"Spoil"` is in the name), animate a token dot along its incoming/outgoing arrows, and update node counts from `event.snapshot.tokens`. |
| **`ACTION_FIRED`** | `{ "source": "USER" \| "SIMPLEX" \| "HYBRID_SIMPLEX", "transition_id": "...", "snapshot": {...} }` | Highlight the fired transition box (**blue** for `USER`, **purple/green** for `SIMPLEX` / `HYBRID_SIMPLEX`), animate tokens flowing along connected arcs, and update the circle counters. |
| **`WAIT`** | — | Show a subtle status pill: *"Waiting — advancing to next event..."* |
| **`TIME_REACHED`** | — | Lock all action buttons (`state.is_finished === true`) and pop up a **Final Summary Modal** showing final client deliveries (`CAFES`, `GROCERS`, `RESTAURANTS`, `BAKERIES`) and total spoiled milk (`P4`). |

> **Note:** Interactive Swagger docs are also live at `http://127.0.0.1:8000/docs` so you can inspect schemas and test payloads directly in the browser.

---

## 3. Exact Endpoint Reference Table

| Endpoint | Request Body (`Content-Type: application/json`) | Success Response (200 / 201) | Error Codes |
|---|---|---|---|
| `GET /config` | None | **ConfigResponse:** defaults from `config.json` (`simulation_end_time`, `initial_milk_income_tokens`, `initial_energy_tokens`, `capacities`, `aging_hours`, `energy_costs`, `client_rewards`). | — |
| `POST /simulations` | **CreateSimRequest:**<br>`{"mode": "hybrid", "initial_milk": 50, "initial_energy": 120, "end_time": 15.0, "client_rewards": {...}}` | **SimulationResponse (201):**<br>`{"session_id": "...", "events": [...], "state": {...}}` | `400`: `initial_milk` or `initial_energy` exceeds tank capacity.<br>`422`: Invalid field type or mode name. |
| `GET /simulations/{session_id}` | None (`session_id` in URL path) | **SimulationStateResponse (200):**<br>`{"session_id": "...", "state": {...}}` | `404`: Unknown `session_id`. |
| `POST /simulations/{session_id}/step` | **StepRequest:**<br>`{"action": "T_bottle_P1"}` or `{"action": "WAIT"}` or `{"action": "SIMPLEX"}` | **SimulationResponse (200):**<br>`{"session_id": "...", "events": [...], "state": {...}}` | `400`: Simulation already finished, or action is not in `available_decisions`.<br>`404`: Unknown `session_id`. |
| `GET /simulations/{session_id}/topology` | None (`session_id` in URL path) | **TopologyResponse (200):**<br>`{"places": [...], "transitions": [...], "arcs": [...]}` | `404`: Unknown `session_id`. |
| `DELETE /simulations/{session_id}` | None (`session_id` in URL path) | `{"status": "deleted", "session_id": "..."}` | `404`: Unknown `session_id`. |
