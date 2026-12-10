"""Plot measured controlled-training results and the independent validation panel."""

from __future__ import annotations

import argparse
from pathlib import Path
from statistics import fmean
from textwrap import fill

from reinforcement_learning.training.records import read_json

COLORS = {"standard_dqn": "#20598f", "human_centric_dqn": "#09765f",
          "fixed_time": "#777285", "density_based": "#a65c28"}
LABELS = {"standard_dqn": "Standard DQN", "human_centric_dqn": "Human-Centric DQN",
          "fixed_time": "Fixed-Time", "density_based": "Density-Based"}
SCENARIOS = {
    "balanced_traffic": "Dengeli", "unbalanced_traffic": "Dengesiz",
    "public_transport_heavy": "Toplu taşıma", "rush_hour": "Yoğun saat", "ambulance_emergency": "Ambulans",
}
LEARNED = ("standard_dqn", "human_centric_dqn")


def _save(plt, figure, target):
    for axis in figure.axes:
        axis.spines[["right", "top"]].set_visible(False)
        axis.grid(axis="y", alpha=0.2)
    figure.savefig(target, metadata={"Date": None})
    plt.close(figure)


def plot_study(study: Path, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "trafficmind-optimization", "font.size": 10})
    output.mkdir(parents=True, exist_ok=True)

    screen = read_json(study / "candidates-10000.json")
    figure, axes = plt.subplots(1, 2, figsize=(11, 5), layout="constrained")
    for id_, ax in zip(LEARNED, axes, strict=True):
        rows = sorted((row for row in screen if row["controller"] == id_), key=lambda row: row["section_s"])
        for i, row in enumerate(rows, 1):
            color = COLORS[id_] if row["violations"] == 0 else "#a06347"
            ax.scatter(row["section_s"], row["score"], c=color, s=120)
            ax.annotate(i, (row["section_s"], row["score"]), ha="center", va="center", color="white", fontsize=8)
        keys = "   ".join(f"{i} {row['recipe']}" for i, row in enumerate(rows, 1))
        ax.set_xlabel(f"Eğitim süresi (s)\n\n{fill(keys, width=65)}", fontsize=8)
        ax.set_ylabel("Seçim skoru (s/araç)" if id_ == "standard_dqn" else "Seçim skoru (s/kişi)")
        ax.set_title(LABELS[id_])
    figure.suptitle("10.000 adımlık tarama · Kahverengi işaret tolerans aşımını gösterir", fontsize=12)
    _save(plt, figure, output / "rl_optimization_screen.svg")

    promoted = read_json(study / "candidates-30000.json")
    cases = read_json(study / "confirmation-cases.json")
    figure, axes = plt.subplots(2, 3, figsize=(12.5, 7.5), layout="constrained")
    for ax, metric, label in zip(axes[0], ("person_s", "vehicle_s", "p95_s"),
                                 ("Kişi beklemesi (s/kişi)", "Araç beklemesi (s/araç)", "Araç P95 (s)"), strict=True):
        for id_ in LEARNED:
            rows = sorted((r for r in promoted if r["controller"] == id_), key=lambda row: row["step"])
            ax.plot([row["step"] for row in rows], [row[metric] for row in rows], marker="o",
                    color=COLORS[id_], label=LABELS[id_])
        ax.set_title(label)
        ax.set_xlabel("Geliştirme paneli · eğitim adımı")
    axes[0, 0].legend(frameon=False, fontsize=8)

    for metric_index, (group, key, label) in enumerate((
        ("waiting", "mean_person_waiting_s", "Doğrulama kişi beklemesi (s/kişi)"),
        ("throughput", "crossed_passengers", "Doğrulama geçen yolcu"),
    )):
        ax = axes[1, metric_index]
        for i, id_ in enumerate(LABELS):
            values = [fmean(row["metrics"][group][key] for row in cases
                            if row["controller"] == id_ and row["scenario"] == scenario)
                      for scenario in SCENARIOS]
            ax.bar([j + (i - 1.5) * 0.19 for j in range(len(values))], values, width=0.18,
                   color=COLORS[id_], label=LABELS[id_])
        ax.set_xticks(range(len(SCENARIOS)), list(SCENARIOS.values()), rotation=30, ha="right", fontsize=8)
        ax.set_title(label)
    axes[1, 0].legend(frameon=False, fontsize=7)

    ax = axes[1, 2]
    for i, id_ in enumerate(LEARNED):
        counts = [sum(row["requested_actions"][action] for row in cases if row["controller"] == id_)
                  for action in range(3)]
        ax.bar([x + (i - 0.5) * 0.32 for x in range(3)], counts, width=0.3, color=COLORS[id_], label=LABELS[id_])
    ax.set_xticks(range(3), ["Koru", "Kuzey–Güney", "Doğu–Batı"])
    ax.set_title("Doğrulama · önerilen aksiyonlar")
    figure.suptitle("Geliştirme eğrileri ve bağımsız 560–574 doğrulama paneli", fontsize=12)
    _save(plt, figure, output / "rl_optimization_validation.svg")

    probe = read_json(study / "fairness-probe.json")
    figure, axes = plt.subplots(2, 3, figsize=(10.5, 6), layout="constrained")
    for ax, (metric, label) in zip(axes.flat, (
        ("person_s", "Kişi beklemesi (s/kişi)"), ("p95_s", "Araç P95 (s)"),
        ("over_90_share", "90 s aşan araç oranı"), ("crossed_passengers", "Geçen yolcu"),
        ("green_switches", "Yeşil değişimi"), ("fairness_interventions", "Adalet müdahalesi"),
    ), strict=True):
        ax.bar(["Kapalı" if row["max_unserved_s"] == "off" else row["max_unserved_s"] + " s" for row in probe],
               [row[metric] for row in probe], color=COLORS["human_centric_dqn"])
        ax.set_title(label)
    figure.suptitle("Aynı Human-Centric ağırlıklarında çalışma anı eşik deneyi", fontsize=12)
    _save(plt, figure, output / "rl_optimization_fairness.svg")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    plot_study(args.study, args.output)


if __name__ == "__main__":
    main()
