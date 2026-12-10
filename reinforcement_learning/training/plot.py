"""Render pilot training curves from saved JSON, with optional Matplotlib."""

from __future__ import annotations

import argparse
from pathlib import Path
from statistics import fmean

from reinforcement_learning.training.records import read_json


def plot(standard: Path, human: Path, output: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    from matplotlib import pyplot as plt

    plt.rcParams.update({"svg.fonttype": "none", "svg.hashsalt": "trafficmind-s07"})
    figure, axes = plt.subplots(4, 2, figsize=(10.5, 10), sharex="col", layout="constrained")
    for column, (path, title, color) in enumerate((
        (standard, "Standard DQN", "#20598f"),
        (human, "Human-Centric DQN", "#137a65"),
    )):
        metadata = read_json(path / "run.json")
        episodes = read_json(path / "episodes.json")
        learning = read_json(path / "learning.json")
        trace = read_json(path / "steps.json")
        evaluations = read_json(path / "validation.json")

        rewards = [row["reward"] for row in episodes]
        episode_steps = [row["step"] for row in episodes]
        axes[0, column].set_title(title, fontweight="bold")
        axes[0, column].plot(episode_steps, rewards, color=color, alpha=0.35, label="Bölüm")
        axes[0, column].plot(episode_steps, [fmean(rewards[max(0, i - 9):i + 1]) for i in range(len(rewards))],
                             color=color, label="Son 10 bölüm")
        axes[0, column].set_ylabel("Bölüm ödülü")
        axes[0, column].legend(loc="best", frameon=False, fontsize=8)

        losses = [row for row in learning if row["loss"] is not None]
        axes[1, column].plot([row["step"] for row in losses], [row["loss"] for row in losses],
                             color=color, linewidth=0.8)
        axes[1, column].set_ylabel("Huber kaybı")

        axes[2, column].plot([row["step"] for row in trace], [row["effective_epsilon"] for row in trace], color=color)
        axes[2, column].set_ylabel("Etkin epsilon")
        axes[2, column].set_ylim(0, 1.05)

        key = metadata["selection_key"]
        checkpoints = sorted({row["step"] for row in evaluations})
        scores = [
            fmean(row["metrics"]["demand"][key] for row in evaluations
                  if row["step"] == step and row["metrics"]["demand"][key] is not None)
            for step in checkpoints
        ]
        axes[3, column].plot(checkpoints, scores, marker="o", color=color)
        axes[3, column].set_ylabel("Talep gecikmesi (s/araç)" if column == 0 else "Talep gecikmesi (s/kişi)")
        axes[3, column].set_xlabel("Eğitim adımı")

        for axis in axes[:, column]:
            axis.grid(axis="y", alpha=0.22)
            axis.axvline(metadata["config"]["learning_starts"], color="#67747d", linestyle=":", linewidth=1)
            axis.spines[["right", "top"]].set_visible(False)
            axis.set_xlim(0, metadata["config"]["total_steps"])

    output.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output, metadata={"Date": None})
    plt.close(figure)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("standard", "human", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    plot(args.standard, args.human, args.output)


if __name__ == "__main__":
    main()
