"""Graphique du planning sur 24 h (pour le rapport / la soutenance).

    python -m energy.plot energy/data/sample_input.json --out energy_plan.png
"""
import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .schema import EnergyInput
from .solver import solve

GRID, SOLAR, BATTERY = "#257de0", "#f47230", "#00b894"
TEXT, MUTED, RULE = "#1f1f1f", "#6b6b6b", "#e4e4e4"


def plot(inp: EnergyInput, out_path: str) -> None:
    res = solve(inp)
    if res.status != "optimal":
        raise SystemExit(f"Pas de solution : {res.status} {res.message}")
    s = res.schedule
    h = [r.hour for r in s]
    solar = [r.solar_used for r in s]
    dis = [r.discharge for r in s]
    grid = [r.grid for r in s]
    demand = [r.demand for r in s]
    level = [r.battery_level for r in s]
    peak_price = max(x.grid_price for x in inp.hours)
    peak_hours = [x.hour for x in inp.hours if x.grid_price == peak_price]

    plt.rcParams.update({"font.size": 10, "text.color": TEXT, "axes.labelcolor": MUTED,
                         "xtick.color": MUTED, "ytick.color": MUTED})
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6.5), sharex=True,
                                   gridspec_kw={"height_ratios": [2, 1], "hspace": 0.35})

    for ax in (ax1, ax2):
        for ph in peak_hours:
            ax.axvspan(ph - 0.5, ph + 0.5, color="#f3f3f3", zorder=0, lw=0)
        ax.grid(axis="y", color=RULE, lw=0.8)
        ax.set_axisbelow(True)
        for side in ("top", "right", "left"):
            ax.spines[side].set_visible(False)
        ax.spines["bottom"].set_color(RULE)
        ax.tick_params(length=0)

    kw = dict(width=0.72, edgecolor="white", linewidth=1.2)
    ax1.bar(h, solar, color=SOLAR, label="Solaire", **kw)
    ax1.bar(h, dis, bottom=solar, color=BATTERY, label="Batterie (décharge)", **kw)
    bottom = [a + b for a, b in zip(solar, dis)]
    ax1.bar(h, grid, bottom=bottom, color=GRID, label="Réseau", **kw)
    ax1.step(h, demand, where="mid", color=TEXT, lw=2, label="Besoin de l'usine")
    ax1.set_ylabel("kWh")
    ax1.set_title("D'où vient l'énergie, heure par heure (au-dessus du besoin = recharge batterie)",
                  loc="left", fontsize=11, color=TEXT)
    ax1.legend(loc="upper left", ncol=4, frameon=False, fontsize=9)
    ax1.set_ylim(0, max(a + g for a, g in zip(bottom, grid)) * 1.25)

    ax2.plot(h, level, color=BATTERY, lw=2, marker="o", ms=4)
    ax2.axhline(inp.battery.capacity_kwh, color=MUTED, lw=1, ls="--")
    ax2.text(h[0], inp.battery.capacity_kwh, " capacité", va="bottom", fontsize=8, color=MUTED)
    ax2.set_ylabel("kWh")
    ax2.set_ylim(0, inp.battery.capacity_kwh * 1.2)
    ax2.set_title("Niveau de la batterie", loc="left", fontsize=11, color=TEXT)
    ax2.set_xticks(h)
    ax2.set_xlabel("Heure")

    k = res.kpis
    fig.text(0.01, 0.005,
             f"Coût total {res.total_cost} DT · {k.solar_share:.0%} du besoin couvert sans réseau · "
             f"zones grises = heures de pointe ({peak_price} DT/kWh)",
             fontsize=8.5, color=MUTED)
    fig.savefig(out_path, dpi=160, bbox_inches="tight", facecolor="white")
    print(f"Graphique enregistré : {out_path}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?", default="energy/data/sample_input.json")
    ap.add_argument("--out", default="energy_plan.png")
    a = ap.parse_args()
    with open(a.input, encoding="utf-8") as f:
        plot(EnergyInput.model_validate(json.load(f)), a.out)
