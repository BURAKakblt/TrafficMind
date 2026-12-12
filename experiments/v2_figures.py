"""Reproduce V2 scientific figures from CPU experiment archives."""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from experiments.final_analysis import METRICS, PERSON
from experiments.final_evaluation import SCENARIOS
from experiments.store import ResultStore
from experiments.v2_analysis import AMBULANCE, DEMAND, FLOW, MAX, OVER, P95, PEOPLE, VEHICLE, compare, main_panel, priority_summary
from experiments.v2_release import PANEL, V1
from experiments.v2_study import WORK

DEST = Path("docs/assets")
COLORS = ("#637589", "#a26334", "#437bb5", "#68975c", "#8965a4", "#007e72")
NAMES = ("Fixed-Time", "Density", "Standard", "Human V1", "Yaklaşım baskısı", "V2 adayı")
SCENARIO_NAMES = ("Dengeli", "Dengesiz", "Toplu taşıma", "Yoğun saat", "Ambulans")


def export(fig, name):
    fig.savefig(DEST / f"v2-{name}.svg", metadata={"Date": None}, bbox_inches="tight")
    plt.close(fig)


def metric_axis(axis, metric):
    label, unit, _ = METRICS[metric]
    axis.set(title=label, ylabel=unit)


def overall(records, controls):
    fig, axes = plt.subplots(3, 3, figsize=(14, 8), layout="constrained")
    fig.suptitle("Bağımsız V2 paneli · 20 trafik seed’i · ortalama ve %95 bootstrap aralığı", fontsize=15)
    for ax, metric in zip(axes.flat, (PERSON, VEHICLE, DEMAND, P95, MAX, FLOW, PEOPLE, OVER, "scientific.unfinished_due_vehicles")):
        rows = compare(main_panel(records), controls, metric, V1)["rows"]
        for i, color in enumerate(COLORS):
            row = rows[controls[i]]
            point = row["mean"]
            if point is None:
                continue
            ci = row["ci95"]
            ax.bar(i, point, color=color, width=.75)
            if ci is not None:
                ax.vlines(i, *ci, color="#25384d")
        ax.set_xticks(range(6), ["Fixed", "Density", "Std", "Human V1", "Baskı", "V2"])
        metric_axis(ax, metric)
    export(fig, "genel-ve-guven-araliklari")


def scenarios(records, controls):
    fig, axes = plt.subplots(2, 2, figsize=(14, 8), layout="constrained")
    fig.suptitle("Senaryo sonuçları ve seed dağılımı · bağımsız panel", fontsize=15)
    main = main_panel(records)
    for ax, metric in zip(axes[0], (PERSON, VEHICLE)):
        for i, (controller, name, color) in enumerate(zip(controls, NAMES, COLORS)):
            points = [compare([r for r in main if r["scenario_id"] == scene], controls, metric, V1,
                              bootstrap=0)["rows"][controller]["mean"] for scene in SCENARIOS]
            ax.bar(np.arange(5) + .13 * (i - 2.5), points, width=.12, label=name, color=color)
        metric_axis(ax, metric)
        ax.set_xticks(range(5), SCENARIO_NAMES)
    axes[0, 0].legend(ncols=3, fontsize=8, frameon=False)
    stats = compare(main, controls, PERSON, V1)["rows"]
    for i, (controller, color) in enumerate(zip(controls, COLORS)):
        values = list(stats[controller]["seeds"].values())
        axes[1, 0].scatter(i + np.linspace(-.2, .2, len(values)), values, color=color, s=13)
    axes[1, 0].set_title("Seed başına kişi beklemesi")
    axes[1, 0].set_ylabel("s/kişi")
    axes[1, 0].set_xticks(range(6), ["Fixed", "Density", "Std", "Human V1", "Baskı", "V2"])
    for i, c in enumerate(controls):
        data = priority_summary(records, c, AMBULANCE, bootstrap=0)
        axes[1, 1].bar(i - .18, data["off"]["mean"], color="#687c93", width=.34, label="Kapalı" if i == 0 else None)
        axes[1, 1].bar(i + .18, data["on"]["mean"], color="#008375", width=.34, label="Açık" if i == 0 else None)
    axes[1, 1].set_xticks(range(6), ["Fixed", "Density", "Std", "Human V1", "Baskı", "V2"])
    axes[1, 1].set(title="Ambulans önceliği · 20 eşleşmiş seed", ylabel="s/ambulans")
    axes[1, 1].legend(frameon=False)
    export(fig, "senaryo-seed-ambulans")


def diagnostics(controls, records):
    fig, axes = plt.subplots(2, 2, figsize=(13, 8), layout="constrained")
    fig.suptitle("Araştırma panelleri · wait dağılımı, adalet ve dayanıklılık", fontsize=15)
    diagnostic = WORK / "diagnostics.jsonl"
    if diagnostic.exists():
        data = [json.loads(line) for line in diagnostic.read_text().splitlines()]
        names = ("human_centric_dqn", "v2_shield_75", "v2_residual")
        for name, color in zip(names, (COLORS[3], COLORS[4], COLORS[5])):
            values = sorted(w["wait"] for r in data if r["controller"] == name
                            for w in r["waits"].values())
            if values:
                axes[0, 0].step(values, 100 * np.arange(1, len(values) + 1) / len(values), label=name, color=color)
        axes[0, 0].legend(frameon=False, fontsize=8)
    axes[0, 0].set(title="Araç bekleme dağılımı · 4000–4003 tanılama", xlabel="s/araç", ylabel="Kümülatif araç oranı (%)")
    lab = ResultStore(WORK / "v2-f-ablation").latest()
    lab_controls = tuple(dict.fromkeys(r["controller_id"] for r in lab))
    if lab_controls:
        result = compare(lab, lab_controls, P95, V1, bootstrap=0)["rows"]
        filtered = [c for c in lab_controls if c in (V1, "v2_shield_75", "v2_residual", controls[-1])
                    or c.startswith("v2_nohard")]
        axes[0, 1].barh(range(len(filtered)), [result[c]["mean"] for c in filtered], color="#437bb5")
        axes[0, 1].set_yticks(range(len(filtered)), [name.removeprefix("v2_") for name in filtered])
    axes[0, 1].set(title="Fairness ve hibrit ablasyonu · 5030–5033", xlabel="Araç P95 (s)")
    durations = (600, 900)
    for c, color, name in zip(controls, COLORS, NAMES):
        duration_score = [compare(ResultStore(WORK / f"v2-f-resilience-{d}").latest(), controls,
                                  DEMAND, V1, bootstrap=0)["rows"][c]["mean"] for d in durations]
        axes[1, 0].plot(durations, duration_score, "o-", color=color, label=name)
    axes[1, 0].set(title="Giriş dahil gecikme · 5020–5023", xlabel="Bölüm (s)", ylabel="s/kişi")
    axes[1, 0].set_xticks(durations)
    axes[1, 0].legend(frameon=False, fontsize=8, ncols=2)
    for c, color, name in zip(controls, COLORS, NAMES):
        main = main_panel(records)
        x = compare(main, controls, PERSON, V1, bootstrap=0)["rows"][c]["mean"]
        y = compare(main, controls, P95, V1, bootstrap=0)["rows"][c]["mean"]
        axes[1, 1].scatter(x, y, color=color, label=name)
    axes[1, 1].set(title="Kişi beklemesi ve uç araç riski", xlabel="s/kişi", ylabel="Araç P95 (s)")
    axes[1, 1].legend(frameon=False, fontsize=8)
    export(fig, "dagilim-ablasyon-dayaniklilik")


def learning(controls, records):
    meta = json.loads((PANEL / "selection.json").read_text())
    fig, axes = plt.subplots(2, 2, figsize=(13, 8), layout="constrained")
    fig.suptitle("Pilot eğitim, çok amaçlı aday seçimi ve strateji kullanımı", fontsize=15)
    pilots = meta["pilot_trials"]
    names = list(pilots)
    for ident in names:
        log = WORK / "models" / ident / "training.json"
        if not log.exists():
            continue
        data = json.loads(log.read_text())
        episodes = data["episodes"]
        values = [e["metrics"]["waiting"]["mean_person_waiting_s"] for e in episodes]
        steps = [e["step"] for e in episodes]
        moving = np.convolve(values, np.ones(20) / 20, mode="valid")
        axes[0, 0].plot(steps[19:], moving, label=data["recipe"]["name"], lw=1)
        score = pilots[ident]["person_score"]
        if score is not None:
            axes[0, 1].scatter(data["elapsed_s"], score, s=27)
            axes[0, 1].annotate(data["recipe"]["name"], (data["elapsed_s"], score), fontsize=7, xytext=(2, 3),
                                textcoords="offset points")
    axes[0, 0].set(title="Eğitim eğrileri · 20 bölüm kayan ortalama", xlabel="Karar adımı", ylabel="İnsan beklemesi (s/kişi)")
    axes[0, 0].legend(ncols=3, fontsize=6, frameon=False)
    axes[0, 1].set(title="CPU süresi ve pilot kişi skoru", xlabel="Duvar süresi (s)", ylabel="Kişi skoru (s/kişi)")
    dev = meta["shared_development"]
    points = [(v["person_score"], v["metrics"][P95], k) for k, v in dev.items() if v["person_score"] is not None]
    frontier = [(x, y) for x, y, _ in points if not any(a <= x and b <= y and (a < x or b < y) for a, b, _ in points)]
    if frontier:
        axes[1, 0].plot(*zip(*sorted(frontier)), color="#008375", linestyle="--")
    for x, y, key in points:
        axes[1, 0].scatter(x, y, s=25, label=key.removeprefix("v2_"))
    axes[1, 0].set(title="Kişi skoru ve P95 Pareto sınırı", xlabel="Kişi skoru (s/kişi)", ylabel="Araç P95 (s)")
    axes[1, 0].legend(ncols=2, fontsize=6, frameon=False)
    chosen = controls[-1]
    selected = [r for r in main_panel(records) if r["controller_id"] == chosen and r["status"] == "success"]
    context = "nihai panel"
    if not any(r["control"]["strategies"] for r in selected):
        selected = [r for r in ResultStore(WORK / "v2-f-ablation").latest()
                    if r["controller_id"] == "v2_residual" and r["status"] == "success"]
        context = "Residual · 5030–5033"
    for index, scenario in enumerate(SCENARIOS):
        group = [r for r in selected if r["scenario_id"] == scenario]
        labels = ("rl", "pressure", "vehicle_fairness")
        bottom = 0
        for label, color in zip(labels, (COLORS[2], COLORS[5], COLORS[4])):
            count = sum(r["control"]["strategies"].get(label, 0) for r in group)
            axes[1, 1].bar(index, count, bottom=bottom, color=color, label=label if index == 0 else None)
            bottom += count
    axes[1, 1].set(title=f"Hibrit kararları · {context}", ylabel="Karar sayısı")
    axes[1, 1].set_xticks(range(5), SCENARIO_NAMES, rotation=15)
    axes[1, 1].legend(frameon=False)
    export(fig, "egitim-pareto-ve-kararlar")


def main():
    plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "trafficmind-v2", "font.size": 9,
                         "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                         "axes.axisbelow": True, "grid.color": "#e2e9f0"})
    records = ResultStore(PANEL).latest()
    before = json.loads((PANEL / "pretest_lock.json").read_text())
    controls = tuple(before["controllers"])
    overall(records, controls)
    scenarios(records, controls)
    diagnostics(controls, records)
    learning(controls, records)


if __name__ == "__main__":
    main()
