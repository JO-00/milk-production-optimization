# Zero-Waste B2B Dairy Micro-Hub (Timed Petri Net + Simplex)

> Specifically, we are modeling a regional B2B dairy micro-hub using a **Timed Petri Net** (the factory simulator) and **Simplex Linear Programming** (the decision brain) to maximize profit with **strictly zero waste**—meaning zero spoiled milk and zero illegal whey dumping.

---

## 🧠 What Problem Are We Solving?

Raw milk starts spoiling the moment it arrives from farms. Depending on how old the milk is, how much electricity (`ENERGY` tokens) we have, and what local businesses are ordering today, the hub must decide in real time how to split incoming milk across three B2B product lines:

1. **Bottled Fresh Milk (Targeted for cafés for example):** Highest freshness requirement (`0–3h` old), `1:1` liter ratio, low energy (`1E`).
2. **Raïb / Cultured Yogurt (`GROCERS/RESTO`):** Tolerates `0–6h` old milk, `1:1` ratio, medium energy (`2E`).
3. **Jben Artisanal Cheese (`P1/P2/P3 -> P7 -> P8 + 3 P9`):** Rescues older milk (`6–10h`) before it hits the `P4` spoilage sink.
   * **The Catch (Mass Conservation):** Every **4L of milk** makes **1 kg of cheese (`P8`)** + **3L of liquid raw whey (`P9`)**.
   * **Zero-Waste Rule:** You cannot dump raw whey down the drain. Every liter of `P9` *must* be filtered, chilled, and valorized (`P9 + 3E -> P10 -> BAKERIES`) for bread/pastry dough.

---

## Architecture

We strictly separate **Environment Physics** from **Decision Intelligence**:

```text
Timed Petri Net (NetState)  --->  Available Transitions  --->  Policy Engine (Simplex)
   ▲                                                                 │
   └────────────────── Fires Optimal Action & Updates Clocks ────────┘
```



* **`DataStructures/` (The Environment):** Discrete-event Timed Petri Net engine. Tracks token counts (`P1..P10`, `ENERGY`, `CAFES`, `GROCERS`, `BAKERIES`), aging clocks (`T_age_P1_P2`, `T_age_P2_P3`, `T_age_P3_P4`), and event-driven clock jumps.
* **`simplex_policy` (The OR Brain):** Uses `scipy.optimize.linprog` + the Petri Net Incidence Matrix $C$ to look ahead across coupled energy, spoilage clocks, and B2B demand caps—maximizing profit while guaranteeing `P4 (Spoiled) == 0` and `P9 (Raw Whey) == 0`.

---

## 🗺️ Quick Cheat Sheet of Places (`P`)

| Place | What It Represents | Notes |
| --- | --- | --- |
| **`P1` / `P2` / `P3`** | Raw milk by age (`0-3h` / `3-6h` / `6-10h`) | Auto-decays via timed transitions |
| **`P4`** | Spoiled milk sink | **Must stay `0`** (hard zero-waste constraint) |
| **`P5` / `P6`** | Bottled Fresh Milk / Raïb Yogurt | Ready for B2B delivery |
| **`P7` -> `P8` + `P9`** | Cheese Vat -> Solid Jben (`P8`) + Raw Whey (`P9`) | `4 P7 + 6E -> 1 P8 + 3 P9` |
| **`P10`** | Valorized Liquid Whey | Filtered & chilled whey sold to bakeries (`P9 + 3E -> P10`) |
| **`ENERGY`** | Available electricity units (`0.1 kWh` tokens) | Pluggable resource pool (ready for our future Solar module) |
| **`CAFES` / `GROCERS` / `BAKERIES`** | B2B customer demand sinks | Terminal revenue sinks |

---

## 🚀 How to Run

#### 1. For Simplex mode (Example for 15 hours)
```bash
python -m MilkProduction.main --mode simplex --time 15
```

Watch the console trace for `[AUTO FIRED]` aging clock jumps and `[SIMPLEX ACTION]` optimal routing decisions.

> Note that the simplex goal is to take a certain petri net configuration about capacities and how much each opration costs in terms of units of energy and balance a certain tradeoff to know how much to dispatch


# Timed Resource-based Petri Net Example


![Alt text](pics/diagram1.svg)
![Alt text](pics/diagram2.svg)

