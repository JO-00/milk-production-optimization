# Milk Production Optimization

This repository implements an end-to-end Operations Research (OR) system for a dairy supply chain and processing plant, covering raw milk pickup, freshness preservation, product blending, production and waste valorization, hourly energy management, and 24/7 workforce scheduling.

The complete mathematical formulations, proofs, numerical examples, and scenario studies are provided in the accompanying PDF report

---

## Problem Overview

In a dairy unit, raw milk arrives from farms, degrades over time if not processed or routed promptly, and must be transformed into finished goods while sharing limited tank capacities, processing equipment, energy, and staff. Each module tackles a distinct operational decision across the chain:

* **Milk Collection (`optimisation du collecte du lait/`)**: Models daily farm-to-plant tanker routing as a Capacitated Vehicle Routing Problem (CVRP) using a Miller–Tucker–Zemlin (MTZ) MILP formulation so $K$ trucks of capacity $Q$ collect farm milk supplies while minimizing total travel distance/cost and avoiding subtours.


* **Collection & Freshness (`collecte_fraicheur/`)**: Models a zero-waste B2B dairy micro-hub where milk ages after milking and is classified by arrival age into freshness classes (P1 < 3h, P2 [3-6h], P3 [6-10h], and P4 > 10h is spoiled), allowing trucks up to two trips with intermediate hub unloading, safety margins, and event-driven re-optimization under disruptions (breakdowns, traffic, delays, accidents).


* **Milk Blending (`blending/`)**: Solves a linear program assigning available milk volumes by source and freshness class to products (bottled milk, raïb, cheese) at minimum purchasing cost (plus shortage penalties) while satisfying demand, freshness eligibility, and linearized fat/protein quality constraints.


* **Milk Production & Pollution (`MilkProduction/` & `Pollution/`)**:
* **Production (`MilkProduction/`)**: Couples a 15-place Timed Petri Net (capturing aging cohorts, intermediate/finished products, `ENERGY`, and client demand pools) with a MILP / Simplex firing policy (`scipy.optimize.milp` / HiGHS) under a receding horizon to maximize delivery revenue while penalizing work-in-progress and urgent aging milk.


* **Pollution (`Pollution/`)**: Extends the chain from spoiled/downgraded milk ($P_4$ / `wasted_milk`) through an 8-place, 7-transition DAG without autonomous clocks, including volume reduction, explicit batch energy costs, and routing across valorization sinks (`industrial_fat`, `animal_feed`, `land_applied`) versus treatment/discharge sinks (`wastewater`, `direct_discharge`).




* **Energy Optimization (`energy/`)**: Optimizes hourly power dispatch over a 24-hour horizon across free daytime solar availability, time-varying grid prices (night, day, peak), and battery charge/discharge cycles with round-trip efficiency losses and end-of-day state-of-charge constraints.


* **Workforce Shift Planning (`StaffHandling/`)**: Schedules 24/7 weekly operations across 7 days and 3 shifts (`A`, `B`, `C`, plus rest `R`) over 252 valid rotation cycles (enforcing shift quotas, forbidding `C -> A` transitions, and adjusting for absenteeism and leave), supporting headcount minimization, optimal cycle search, and existing-team evaluation via overtime, cross-skilling (`Cov(r)`), and hiring.



---

## Repository Structure

```text
.
├── blending/
│   ├── api.py, model.py, solver.py, scenarios.py, schema.py, loader.py
│   ├── data/
│   ├── tests/
│   └── README.md
├── collecte_fraicheur/
│   ├── api.py, engine.py, model.py, solver.py, graph.py, economics.py, scenarios.py
│   ├── data/, tests/, config.py, config.json
│   └── README.md
├── energy/
│   ├── api.py, model.py, solver.py, plot.py, scenarios.py, schema.py
│   ├── data/, tests/
│   └── README.md
├── MilkProduction/
│   ├── API/app.py, main.py
│   ├── Schema/ (data_structures.py, defaults.py, petri_net.py)
│   ├── Simulation/ (engine.py, input_parser.py, run.py)
│   ├── Operate/ (scheduled_transitions.py, simplexe_policy.py)
│   ├── Utils/, pics/
│   ├── specs.md
│   └── README.md
├── optimisation du collecte du lait/
│   ├── Dockerfile, main.py, solveur.py, exemple.json, requirements.txt
│   └── README.md
├── Pollution/
│   ├── API/app.py, main.py
│   ├── Schema/ (defaults.py, net_structs.py)
│   ├── Simulation/ (engine/run, input_parser)
│   ├── Operate/ (helpers.py, simplexe_policy.py)
│   ├── Config/, Helpers/, config.json
│   ├── m1.md
│   └── README.md
├── StaffHandling/
│   ├── app.py, Models.py, Adjust_Staff_Comosition.py, guessStaffComposition.py, DataExtraction.py
│   └── readme_24_7_factory_workforce_shift_optimizer.md
├── CommonUtils/prettifier.py
├── frontend/ (Dockerfile.prod, index.html, package.json, src/, vite.config.js)
├── nginx/nginx.conf
├── docker/python.Dockerfile
├── compose.yml
├── LICENSE
└── README.md

```

---

## Technical Subdirectory Notes (`.md` Files)

Detailed module documentation in the subdirectories includes:

* `blending/README.md`
* `collecte_fraicheur/README.md`
* `energy/README.md`
* `MilkProduction/README.md` and `MilkProduction/specs.md`
* `optimisation du collecte du lait/README.md`
* `Pollution/README.md` and `Pollution/m1.md`
* `StaffHandling/readme_24_7_factory_workforce_shift_optimizer.md`

---

## Running the Project

Start all services with Docker Compose:

```bash
docker compose up --build

```

Then open `http://localhost:8080` in your browser.