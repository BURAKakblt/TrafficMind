"""Generate figures from recorded final-study data."""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
from statistics import fmean, stdev

from reinforcement_learning.training.optimization_plot import COLORS, LABELS, SCENARIOS, _save
from reinforcement_learning.training.records import read_json

FAMILIES = ("standard_dqn", "human_centric_dqn")
SEED_STYLE = {7: ":", 21: "--", 42: "-."}


def mean_band(ax, series, color):
    points = sorted(set.intersection(*(set(values) for values in series)))
    means = [fmean(values[step] for values in series) for step in points]
    spread = [stdev(values[step] for values in series) for step in points]
    ax.plot(points, means, color=color, label="Üç seed ortalaması", linewidth=2)
    ax.fill_between(points, [m-s for m, s in zip(means, spread)], [m+s for m, s in zip(means, spread)],
                    color=color, alpha=0.15)


def grouped_series(rows, field: str) -> dict[int, float]:
    groups = defaultdict(list)
    for row in rows:
        if row[field] is not None:
            groups[(row["step"] + 4_999) // 5_000 * 5_000].append(row[field])
    return {step: fmean(values) for step, values in groups.items()}


def plot_learning(plt, output: Path, runs, checkpoints):
    figure, axes = plt.subplots(3, 2, figsize=(12, 10), layout="constrained")
    for column, controller in enumerate(FAMILIES):
        traces = {row: [] for row in range(3)}
        for run in (row for row in runs if row["controller"] == controller):
            seed = run["policy_seed"]
            folder = Path(run["run"])
            learning, episodes = (read_json(folder / (name + ".json")) for name in ("learning", "episodes"))
            for index, values in enumerate((
                grouped_series(episodes, "reward"), grouped_series(learning, "loss"),
                grouped_series(learning, "exploration_rate"),
            )):
                traces[index].append(values)
                axes[index, column].plot(list(values), list(values.values()), linestyle=SEED_STYLE[seed],
                                        color=COLORS[controller], alpha=0.7, label=str(seed))
        for index, label in enumerate(("Bölüm ödülü", "Huber kaybı", "Epsilon")):
            ax = axes[index, column]
            mean_band(ax, traces[index], COLORS[controller])
            ax.set_title(f"{LABELS[controller]} · {label}")
            ax.set_xlabel("Eğitim adımı · 5.000 adımlık dilim")
    axes[0, 0].legend(frameon=False, fontsize=8)
    figure.suptitle("CPU öğrenme eğrileri · Taralı alan örneklem standart sapması", fontsize=13)
    _save(plt, figure, output / "rl_final_learning.svg")

    figure, axes = plt.subplots(2, 3, figsize=(14, 8), layout="constrained")
    for index, (metric, label) in enumerate((
        ("person_s", "Kişi beklemesi (s/kişi)"), ("demand_person_s", "Giriş dahil kişi gecikmesi (s/kişi)"),
        ("vehicle_s", "Araç beklemesi (s/araç)"), ("p95_s", "Araç P95 (s)"),
        ("max_s", "Ortalama araç maksimumu (s)"), ("crossed_vehicles", "Geçen araç"),
    )):
        ax = axes.flat[index]
        for controller in FAMILIES:
            series = []
            for seed in SEED_STYLE:
                matches = [r for r in checkpoints if r["controller"] == controller and r["policy_seed"] == seed
                           and r["origin"] == "100k"]
                values = {r["step"]: r[metric] for r in matches}
                series.append(values)
                ax.plot(list(values), list(values.values()), color=COLORS[controller],
                        linestyle=SEED_STYLE[seed], alpha=0.45)
            mean_band(ax, series, COLORS[controller])
        ax.set_title(label)
        ax.set_xlabel("Geliştirme checkpoint’i")
    handles = [axes[0, 0].lines[3], axes[0, 0].lines[7]]
    axes[0, 0].legend(handles, [LABELS[c] for c in FAMILIES], frameon=False, fontsize=8)
    figure.suptitle("510–524 geliştirme paneli · Üç seed ve örneklem standart sapması", fontsize=13)
    _save(plt, figure, output / "rl_final_checkpoints.svg")


def plot_probes(plt, study: Path, output: Path):
    fairness = read_json(study / "fairness.json")
    reward = read_json(study / "reward.json")
    figure, axes = plt.subplots(2, 3, figsize=(12, 7), layout="constrained")
    for i, (metric, label) in enumerate((
        ("person_s", "Kişi beklemesi"), ("p95_s", "Araç P95"), ("max_s", "Ortalama araç maksimumu"),
    )):
        for seed in SEED_STYLE:
            hard = [next(r[metric] for r in fairness if r["policy_seed"] == seed and r["threshold"] == threshold)
                    for threshold in ("off", "60", "90", "120")]
            costs = [next(r[metric] for r in reward if r["policy_seed"] == seed and r["vehicle_weight"] == weight)
                     for weight in (0, 1.25)]
            axes[0, i].plot(["Kapalı", "60 s", "90 s", "120 s"], hard, marker="o",
                            linestyle=SEED_STYLE[seed], label=str(seed))
            axes[1, i].plot(["Kişi", "Karma"], costs, marker="o", linestyle=SEED_STYLE[seed], label=str(seed))
        axes[0, i].set_title(f"Hard eşik · {label} (s)")
        axes[1, i].set_title(f"Ödül eğitimi · {label} (s)")
    axes[0, 0].legend(title="Ajan seed’i", frameon=False)
    figure.suptitle("525–539 ön karar paneli · Sabit ağırlık adalet probu ve eşleşmiş ödül taraması")
    _save(plt, figure, output / "rl_final_probes.svg")


def plot_independent(plt, study: Path, output: Path, runs):
    results = read_json(study / "independent-cases.json")
    aggregates = read_json(study / "independent.json")
    artifacts = read_json(study / "artifacts.json")
    chosen = {row["controller"]: row["policy_seed"] for row in artifacts}
    groups = {}
    for controller in LABELS:
        groups[controller] = [r for r in results if r["controller"] == controller
                              and (r["role"] == "classic" or (r["role"] == "selected"
                                   and r["policy_seed"] == chosen.get(controller)))]
    figure, axes = plt.subplots(2, 3, figsize=(15, 8), layout="constrained")
    measures = (
        ("waiting", "mean_person_waiting_s", "Kişi beklemesi (s/kişi)"),
        ("waiting", "mean_vehicle_waiting_s", "Araç beklemesi (s/araç)"),
        ("demand", "mean_demand_delay_person_s", "Giriş dahil kişi gecikmesi (s/kişi)"),
        ("fairness", "p95_vehicle_waiting_s", "Araç P95 (s)"),
        ("fairness", "max_vehicle_waiting_s", "Ortalama araç maksimumu (s)"),
        ("throughput", "crossed_passengers", "Geçen yolcu"),
    )
    for ax, (group, metric, label) in zip(axes.flat, measures, strict=True):
        for i, (controller, cases) in enumerate(groups.items()):
            if not cases:
                continue
            values = [fmean(r["metrics"][group][metric] for r in cases if r["scenario"] == s) for s in SCENARIOS]
            ax.bar([j+(i-1.5)*0.2 for j in range(len(values))], values, 0.19,
                   color=COLORS[controller], label=LABELS[controller])
        ax.set_title(label)
        ax.set_xticks(range(len(SCENARIOS)), list(SCENARIOS.values()), rotation=25, ha="right", fontsize=8)
    axes[0, 0].legend(frameon=False, fontsize=7)
    figure.suptitle("580–594 bağımsız paneli · Seçili modeller ve klasik kontrolcüler")
    _save(plt, figure, output / "rl_final_scenarios.svg")

    figure, axes = plt.subplots(1, 3, figsize=(14, 4.6), layout="constrained")
    for controller in FAMILIES:
        rows = groups[controller]
        if rows:
            for j, key in enumerate(("requested_actions", "applied_actions")):
                counts = [sum(row[key][action] for row in rows) for action in range(3)]
                offset = 0.18 if controller == "human_centric_dqn" else -0.18
                axes[j].bar([i+offset for i in range(3)], counts, width=0.34,
                            color=COLORS[controller], label=LABELS[controller])
        for row in (r for r in runs if r["controller"] == controller):
            result = next(r for r in aggregates if r["controller"] == controller and r["role"] == "100k_best"
                          and r["policy_seed"] == row["policy_seed"])
            axes[2].scatter(row["training_elapsed_s"] / 60, result["person_s"], color=COLORS[controller])
            offset = (4, 4) if controller == "human_centric_dqn" else (4, -8)
            axes[2].annotate(str(row["policy_seed"]), (row["training_elapsed_s"] / 60, result["person_s"]),
                             xytext=offset, textcoords="offset points")
    for j, label in enumerate(("Önerilen aksiyonlar", "Uygulanan aksiyonlar")):
        axes[j].set_title(label)
        axes[j].set_xticks(range(3), ["Koru", "Kuzey–Güney", "Doğu–Batı"])
    axes[0].legend(frameon=False, fontsize=8)
    axes[2].set_title("100.000 adımın süre ve performansı")
    axes[2].set_xlabel("Toplam eğitim süresi (dk)")
    axes[2].set_ylabel("En iyi yeni checkpoint kişi beklemesi (s/kişi)")
    figure.suptitle("Bağımsız doğrulama aksiyonları ve CPU maliyeti")
    _save(plt, figure, output / "rl_final_actions_runtime.svg")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--probes-only", action="store_true")
    args = parser.parse_args()
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "trafficmind-final-training", "font.size": 10})
    args.output.mkdir(parents=True, exist_ok=True)
    plot_probes(plt, args.study, args.output)
    if not args.probes_only:
        runs = read_json(args.study / "runs.json")
        plot_learning(plt, args.output, runs, read_json(args.study / "checkpoints.json"))
        plot_independent(plt, args.study, args.output, runs)


if __name__ == "__main__":
    main()
