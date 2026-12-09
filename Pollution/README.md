# Pollution (Spoiled Milk Waste Management DAG / Petri Net API)

## 1. What You Are Building (The Big Picture)

You are building an **interactive visual dashboard** for a non-time-based, decision-driven spoiled milk waste management Petri net / DAG.

* **The Visual Canvas:** Render a flow diagram where **Places** hold tokens (`wasted_milk`, `energy_reserve`, `concentrated_waste`, and sink places like `animal_feed`, `land_applied`, `industrial_fat`, `wastewater`, `direct_discharge`) and **Transitions** represent treatment/routing steps (`volume_reduction`, `animal_feed_prep`, `land_app`, `fat_recovery`, `direct_liquid_route`, `concentrated_to_wastewater`, `concentrated_to_discharge`) connected by weighted **Arcs**.


* **No Clock / Step-Driven:** Unlike a timed clock simulation, this model advances step-by-step via discrete transition firings (`fire_transition`) and MILP/Simplex optimization (`solve_optimal_plan`, `simplex_policy`).


* **Stateless API Contract:** Each request passes the current `tokens` dictionary (and optional `config` / `config_path` / `sink_weights`), and the backend returns updated `tokens`, `capacities`, `available_transitions`, or optimization plans without interactive `input()` prompts.



---

## 2. How to Run the API

Start the FastAPI server from the `RO/` directory so `Pollution` resolves cleanly:

```bash
uvicorn Pollution.api:app --reload

```

Interactive OpenAPI / Swagger UI is available at `[http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)`.

---

## 3. Endpoints, Arguments, Responses & What to Put in the UI

### A. `GET /health`

* **Arguments:** None.
* **What it returns:**
```json
{ "status": "ok" }

```


* **What to put in the UI:** Optional connection indicator / health badge in the top bar or status footer.

---

### B. `POST /sim/init`

* **Arguments (JSON Body, optional):**
```json
{
  "config_path": "config.json",
  "config": {
    "inputs": { "wasted_milk": 10, "energy_reserve": 20.0 },
    "costs": {
      "volume_reduction": { "n_input_milk": 2, "energy_cost": 1.0, "f_k": null },
      "animal_feed_prep": { "n_input_milk": 1, "energy_cost": 1.0, "f_k": null },
      "land_app": { "n_input_milk": 1, "energy_cost": 1.0, "f_k": null },
      "fat_recovery": { "n_input_milk": 1, "energy_cost": 2.0, "f_k": null }
    },
    "capacities": {
      "wastewater": 20,
      "direct_discharge": 10,
      "animal_feed_diversion": 15,
      "land_agronomic_application": 15,
      "industrial_fat_recovery": 15
    },
    "sink_weights": {
      "industrial_fat": 10.0,
      "animal_feed": 8.0,
      "land_applied": 5.0,
      "wastewater": -2.0,
      "direct_discharge": -10.0,
      "wasted_milk": 0.0,
      "concentrated_waste": -1.0
    }
  }
}

```


* If `config` is supplied, it is validated against `MilkWasteConfig`; otherwise `load_config(config_path)` loads from `config_path` or `USER_CONFIG_DICT`.




* **What it returns:**
```json
{
  "config": { ... },
  "tokens": {
    "wasted_milk": 10.0,
    "energy_reserve": 20.0,
    "concentrated_waste": 0.0,
    "animal_feed": 0.0,
    "land_applied": 0.0,
    "industrial_fat": 0.0,
    "wastewater": 0.0,
    "direct_discharge": 0.0
  },
  "capacities": {
    "animal_feed": 15,
    "land_applied": 15,
    "industrial_fat": 15,
    "wastewater": 20,
    "direct_discharge": 10
  },
  "available_transitions": ["volume_reduction", "animal_feed_prep", "land_app", "fat_recovery", "direct_liquid_route"]
}

```


* **What to put in the UI:**
* A **Setup / Config Panel** where the user can pick a preset/config path or edit initial milk/energy, sink capacities, and `sink_weights`, then click **"Initialize / Reset"**.
* Render place token badges (`tokens[pid]`) and sink capacity bars/ratios (`tokens[pid] / capacities[pid]`) on the canvas.


* Populate the **Action Controls** with buttons for each ID in `available_transitions`.





---

### C. `POST /sim/step`

* **Arguments (JSON Body):**
```json
{
  "tokens": {
    "wasted_milk": 10.0,
    "energy_reserve": 20.0,
    "concentrated_waste": 0.0,
    "animal_feed": 0.0,
    "land_applied": 0.0,
    "industrial_fat": 0.0,
    "wastewater": 0.0,
    "direct_discharge": 0.0
  },
  "transition_id": "fat_recovery",
  "batch_size": 3,
  "chosen_target_id": null,
  "config": null,
  "config_path": "config.json"
}

```


* `tokens` *(required)*: Current marking map.
* `transition_id` *(required)*: ID of the transition to fire.
* `batch_size` *(optional, `>= 1`)*: Custom batch size `k` (useful for `fat_recovery`).


* `chosen_target_id` *(optional)*: Target place ID if routing to a specific target.
* `config` / `config_path` *(optional)*: Config source used to reconstruct the net.


* **What it returns (HTTP 200):**
```json
{
  "fired": true,
  "transition_id": "fat_recovery",
  "batch_size": 3,
  "energy_cost": 6.0,
  "tokens": { ... },
  "capacities": { ... },
  "available_transitions": [ ... ]
}

```


* **HTTP 404:** Unknown `transition_id`.
* **HTTP 409:** Transition cannot fire from the current `tokens` (e.g., insufficient milk/energy or downstream sink capacity full).


* **What to put in the UI:**
* Clickable **Transition Buttons** for every item in `available_transitions`, plus an optional numeric **Batch Size (`k`)** input when firing `fat_recovery`.


* Update all place token counts, sink fill meters, and enabled/disabled transition buttons from the response.
* Show a toast or banner with `energy_cost` spent on the step, and display an error alert on `409`/`404`.



---

### D. `POST /sim/plan`

* **Arguments (JSON Body):**
```json
{
  "tokens": {
    "wasted_milk": 10.0,
    "energy_reserve": 20.0,
    "concentrated_waste": 0.0,
    "animal_feed": 0.0,
    "land_applied": 0.0,
    "industrial_fat": 0.0,
    "wastewater": 0.0,
    "direct_discharge": 0.0
  },
  "sink_weights": {
    "industrial_fat": 10.0,
    "animal_feed": 8.0,
    "land_applied": 5.0,
    "wastewater": -2.0,
    "direct_discharge": -10.0,
    "wasted_milk": 0.0,
    "concentrated_waste": -1.0
  },
  "choices": null,
  "config": null,
  "config_path": "config.json"
}

```


* `sink_weights` *(optional)*: Overrides `config.sink_weights` for objective scoring (`sink_weights` rewards/penalties minus batch energy cost).


* `choices` *(optional)*: Subset of candidate transition IDs; defaults to `get_available_transitions(net, state)` if omitted.


* **What it returns:**
```json
{
  "optimal_plan": {
    "animal_feed_prep": 5,
    "land_app": 5
  },
  "recommended_transition": "animal_feed_prep",
  "available_transitions": ["volume_reduction", "animal_feed_prep", "land_app", "fat_recovery", "direct_liquid_route"]
}

```


* Note: `/sim/plan` is **advisory only**—it computes the MILP/Simplex firing counts (`sigma`) under capacity bounds (`-M0 <= C @ sigma <= Cap - M0`) and picks the next `recommended_transition` without mutating `tokens`.




* **What to put in the UI:**
* A **"Compute Optimal Plan"** button and `sink_weights` sliders/inputs so users can see how changing weights shifts the solver's recommendation.
* Display `optimal_plan` as a recommended firing-count badge on each transition box (e.g., `x5`) and highlight `recommended_transition` with an **"Apply Recommended Move"** button that calls `POST /sim/step` with that `transition_id` (supporting a hybrid manual + AI workflow).



---

### E. `POST /sim/run-auto`

* **Arguments (JSON Body):**
```json
{
  "tokens": {
    "wasted_milk": 10.0,
    "energy_reserve": 20.0,
    "concentrated_waste": 0.0,
    "animal_feed": 0.0,
    "land_applied": 0.0,
    "industrial_fat": 0.0,
    "wastewater": 0.0,
    "direct_discharge": 0.0
  },
  "mode": "simplex",
  "max_steps": 50,
  "sink_weights": null,
  "config": null,
  "config_path": "config.json"
}

```


* `mode`: `"simplex"` (uses `simplex_policy` at each step) or `"auto"` (deterministically picks `choices[0]` at each step).
* `max_steps`: Integer between `1` and `500` (default `50`).


* **What it returns:**
```json
{
  "mode": "simplex",
  "steps_executed": 10,
  "stop_reason": "no_available_transitions",
  "history": [
    {
      "step": 1,
      "transition_id": "animal_feed_prep",
      "tokens": { ... }
    }
  ],
  "tokens": { ... },
  "capacities": { ... },
  "available_transitions": []
}

```


* Possible `stop_reason` values: `"no_available_transitions"`, `"simplex_no_beneficial_transition"`, `"max_steps_reached"`, or `"transition_failed:<id>"`.


* **What to put in the UI:**
* A **"Run Autopilot"** control with a `mode` selector (`"simplex"` vs. `"auto"`) and `max_steps` input.
* A **Step Timeline / Replay Bar** (Play, Pause, Step Forward/Back, Speed) that steps through `history` item by item, animating each fired transition and updating token counts up to the final state.
* A **End-of-Run Summary Card** displaying `stop_reason`, `steps_executed`, and final sink levels vs. capacities.



---

## 4. Quick Reference Table

| Endpoint | Method | Key Request Fields | Main Response Fields | UI Role |
| --- | --- | --- | --- | --- |
| `/health` | `GET` | None | `status` | Health indicator |
| `/sim/init` | `POST` | `config_path?`, `config?` | `config`, `tokens`, `capacities`, `available_transitions` | Init form & initial canvas state |
| `/sim/step` | `POST` | `tokens`, `transition_id`, `batch_size?`, `chosen_target_id?`, `config?`, `config_path?` | `fired`, `transition_id`, `batch_size`, `energy_cost`, `tokens`, `capacities`, `available_transitions` | Single manual transition execution |
| `/sim/plan` | `POST` | `tokens`, `sink_weights?`, `choices?`, `config?`, `config_path?` | `optimal_plan`, `recommended_transition`, `available_transitions` | Solver targets (`sigma`) & AI move suggestion |
| `/sim/run-auto` | `POST` | `tokens`, `mode`, `max_steps`, `sink_weights?`, `config?`, `config_path?` | `mode`, `steps_executed`, `stop_reason`, `history`, `tokens`, `capacities`, `available_transitions` | Batch rollout & step-by-step replay |