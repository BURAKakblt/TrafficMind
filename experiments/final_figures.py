"""Render publication figures from the archived S10 results (requires matplotlib)."""

from __future__ import annotations

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

from experiments.final_analysis import METRICS, PERSON, analyze, priority_analysis
from experiments.final_evaluation import CONTROLLERS, PANEL, SCENARIOS
from experiments.provenance import PROJECT_ROOT
from experiments.store import ResultStore

PEOPLE = "throughput.crossed_passengers"
VEHICLES = "throughput.crossed_vehicles"
WAIT = "waiting.mean_vehicle_waiting_s"
P95 = "fairness.p95_vehicle_waiting_s"
MAX = "fairness.max_vehicle_waiting_s"
DEMAND = "demand.mean_demand_delay_person_s"
LABELS = ("Fixed-Time", "Density", "Standard DQN", "Human-Centric")
SHORT = ("Dengeli", "Dengesiz", "Toplu taşıma", "Yoğun saat", "Ambulans")
COLORS = ("#607080", "#a05b2c", "#356db1", "#008377")
DESTINATION = PROJECT_ROOT / "docs" / "assets"


def save(fig, filename):
    fig.savefig(DESTINATION / f"s10-{filename}.svg", bbox_inches="tight", metadata={"Date": None})
    plt.close(fig)


def label(ax, metric, axis="y"):
    title, unit, _ = METRICS[metric]
    ax.set_title(title, loc="left", fontweight="bold")
    getattr(ax, f"set_{axis}label")(unit)


def legend(fig):
    fig.legend(handles=[Line2D([0], [0], lw=4, color=color, label=name)
                        for color, name in zip(COLORS, LABELS)],
               loc="outside lower center", ncols=4, frameon=False)


def bars(ax, values, names, metric, colors):
    label(ax, metric)
    xs = np.arange(len(names))
    observed = [(x, row, color) for x, row, color in zip(xs, values, colors) if row["mean"] is not None]
    for x, row, color in observed:
        error = None if row["ci95"] is None else row["ci95"][1] - row["mean"]
        ax.bar(x, row["mean"], color=color, yerr=error, capsize=3, width=.65)
    ax.set_xticks(xs, names)
    ax.set_ylim(bottom=0)


def main():
    records = ResultStore(PANEL).latest()
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 10, "svg.fonttype": "none", "svg.hashsalt": "trafficmind-s10",
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
        "axes.axisbelow": True, "grid.color": "#e5edf3", "text.color": "#172e43",
    })
    overall = {metric: analyze(records, metric) for metric in METRICS}
    by_scenario = {metric: [analyze(records, metric, scenario=s) for s in SCENARIOS] for metric in METRICS}
    abbreviated = ("Fixed", "Density", "Std", "Human")
    for filename, title, metrics in (
        ("overview", "Ana panel · ortalama ve %95 güven aralığı", (PERSON, WAIT, DEMAND, P95, MAX, PEOPLE)),
        ("flow-and-fairness", "Geçiş ve uzun bekleme · ortalama ve %95 güven aralığı",
         (VEHICLES, PEOPLE, "fairness.share_over_threshold", "scientific.approach_wait_gap_s",
          "scientific.fairness_interventions", "scientific.unfinished_due_vehicles")),
    ):
        fig, axes = plt.subplots(2, 3, figsize=(12, 6.5), layout="constrained")
        fig.suptitle(title, fontweight="bold", fontsize=15)
        for ax, metric in zip(axes.flat, metrics):
            bars(ax, [overall[metric]["stats"][c] for c in CONTROLLERS], abbreviated, metric, COLORS)
        save(fig, filename)

    fig, axes = plt.subplots(2, 1, figsize=(12, 7), layout="constrained")
    fig.suptitle("Senaryolara göre performans ve seed belirsizliği", fontweight="bold", fontsize=15)
    for ax, metric in zip(axes, (PERSON, WAIT)):
        label(ax, metric)
        for i, (controller, color) in enumerate(zip(CONTROLLERS, COLORS)):
            rows = [panel["stats"][controller] for panel in by_scenario[metric]]
            ax.bar(np.arange(5) + .2 * (i - 1.5), [r["mean"] for r in rows], width=.18, color=color,
                   yerr=[r["ci95"][1] - r["mean"] for r in rows], capsize=2)
        ax.set_xticks(range(5), SHORT)
    legend(fig)
    save(fig, "scenarios")

    fig, axes = plt.subplots(2, 1, figsize=(12, 7), layout="constrained")
    fig.suptitle("Human-Centric · eşleşmiş referanslara göre değişim", fontweight="bold", fontsize=15)
    for ax, metric in zip(axes, (PERSON, WAIT)):
        ax.set_title(METRICS[metric][0], loc="left", fontweight="bold")
        ax.set_ylabel("İyileşme (%)")
        ax.axhline(0, color="#334155", lw=1)
        panels = [overall[metric], *by_scenario[metric]]
        for i, (reference, color) in enumerate(zip(CONTROLLERS[:-1], COLORS)):
            ax.bar(np.arange(6) + .24 * (i - 1),
                   [p["human_vs"][reference]["improvement_pct"] for p in panels],
                   color=color, width=.22)
        ax.set_xticks(range(6), ("Genel", *SHORT))
    fig.legend(handles=[Line2D([0], [0], lw=4, color=color, label=name)
                        for color, name in zip(COLORS[:3], LABELS[:3])],
               loc="outside lower center", ncols=3, frameon=False)
    save(fig, "improvements")

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), layout="constrained")
    ax, distribution = axes
    grid = np.array([[p["stats"][c]["mean"] for c in CONTROLLERS] for p in by_scenario[PERSON]])
    im = ax.imshow(grid, cmap="GnBu", aspect="auto")
    ax.grid(False)
    for i, j in np.ndindex(grid.shape):
        ax.text(j, i, f"{grid[i,j]:.1f}", ha="center", va="center",
                color="white" if grid[i, j] > (grid.min() + grid.max()) / 2 else "#152b3e")
    ax.set_xticks(range(4), abbreviated)
    ax.set_yticks(range(5), SHORT)
    ax.set_title("Senaryo × algoritma · s/kişi", loc="left", fontweight="bold")
    fig.colorbar(im, ax=ax, shrink=.8)
    label(distribution, PERSON)
    for index, (controller, color) in enumerate(zip(CONTROLLERS, COLORS)):
        samples = list(overall[PERSON]["stats"][controller]["seeds"].values())
        distribution.scatter(index + np.linspace(-.12, .12, len(samples)), samples, color=color)
    distribution.set_xticks(range(4), abbreviated)
    distribution.set_xlabel("Her nokta bir trafik seed’i")
    save(fig, "heatmap-and-seeds")

    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5), layout="constrained")
    ax, tradeoff = axes
    ambulance = priority_analysis(records, "emergency.total_ambulance_waiting_s")
    xs = np.arange(4)
    for key, offset, color, title in (("reference", -.18, "#6d7e92", "Kapalı"), ("candidate", .18, "#008377", "Açık")):
        ax.bar(xs + offset, [ambulance[c][key] for c in CONTROLLERS], width=.34, label=title, color=color)
    ax.set_xticks(xs, abbreviated)
    ax.set_ylabel("s/ambulans")
    ax.set_title("Ambulans önceliği · 5 eşleşmiş seed", loc="left", fontweight="bold")
    ax.legend(frameon=False)
    for controller, color, title in zip(CONTROLLERS, COLORS, LABELS):
        x = list(overall[PERSON]["stats"][controller]["seeds"].values())
        y = list(overall[P95]["stats"][controller]["seeds"].values())
        tradeoff.scatter(x, y, color=color, label=title)
    tradeoff.set_xlabel("Ortalama insan beklemesi (s/kişi)")
    tradeoff.set_ylabel("Ortalama araç P95 (s)")
    tradeoff.set_title("İnsan beklemesi ve P95", loc="left", fontweight="bold")
    tradeoff.legend(frameon=False, fontsize=8)
    save(fig, "ambulance-and-tradeoffs")


if __name__ == "__main__":
    main()
