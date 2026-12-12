"""Fixed-protocol final DQN study with paired diagnostics and checkpoint selection."""

from __future__ import annotations

import argparse
from dataclasses import replace
from pathlib import Path
from statistics import fmean, median
import re
import time

import numpy as np
import torch
from stable_baselines3 import DQN

from reinforcement_learning.training.config import TrainingConfig
from reinforcement_learning.training.environment import fairness_config, validation_overrides
from reinforcement_learning.training.optimization import (
    checkpoint_dir, classic_panel, metrics_for, order, rank, run_stage, study_config,
)
from reinforcement_learning.training.records import read_json, validate, write_json, write_table
from reinforcement_learning.training.train import publish_model, sha256
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.learned import LearnedPolicyController, MODELS_ROOT, ModelCard, PROJECT_ROOT
from simulation.controllers.runner import ControlledSession
from simulation.scenarios import build_settings, get_scenario, planned_demand

SEEDS = (7, 21, 42)
CONTROLLERS = ("standard_dqn", "human_centric_dqn")
HUMAN = CONTROLLERS[1]
RESEARCH_STUDY = "opt-20261210-v1"
PROBE_START = 525
HOLDOUT_START = 580
FINAL_STEPS = 100_000
PROBE_STEPS = 20_000


def steady(steps: int, panel: int, seed: int = 7, hard: int = 90, weight: float = 0):
    return replace(
        study_config(panel), total_steps=steps, training_seed=seed, gamma=0.97,
        target_update_interval=2000, exploration_fraction=0.5, exploration_final_eps=0.10,
        max_unserved_s=hard, vehicle_weight=weight,
    )


def research_checkpoint(controller: str, seed: int) -> Path:
    name = "steady" if seed == 7 else f"steady-seed{seed}"
    return checkpoint_dir(RESEARCH_STUDY, controller, name, 20000 if controller == HUMAN else 30000)


def fingerprints(rows):
    return {(r["scenario"], r["traffic_seed"]): r["demand_fingerprint"] for r in rows}


def ranked_cases(rows, reference, controller):
    if fingerprints(rows) != fingerprints(reference) or len(rows) != len(reference):
        raise RuntimeError(f"traffic demand mismatch for {controller}")
    metrics = metrics_for(rows)
    return {**metrics, **rank(metrics, metrics_for(reference), controller)}


def load_verified(path: Path):
    state = read_json(path / "state.json")
    model_path = path / "model.zip"
    digest = sha256(model_path)
    if digest != state["checksums"]["model.zip"]:
        raise ValueError(f"checkpoint SHA-256 mismatch: {model_path}")
    return DQN.load(model_path, device="cpu"), digest


def improvement(candidate: list[dict], reference: list[dict]) -> bool:
    by_seed = {row["policy_seed"]: row for row in reference}
    proposed = {row["policy_seed"]: row for row in candidate}
    if set(by_seed) != set(SEEDS) or set(proposed) != set(SEEDS):
        raise ValueError("a paired decision requires all three seeds")
    if any(row["violations"] or row["score"] > by_seed[seed]["score"] * 1.02
           for seed, row in proposed.items()):
        return False
    delta = {key: fmean(row[key] - by_seed[seed][key] for seed, row in proposed.items())
             for key in ("score", "p95_s", "max_s")}
    return (delta["score"] <= 0 and max(delta["p95_s"], delta["max_s"]) <= 0
            and min(delta["p95_s"], delta["max_s"]) < 0)


def fairness_probe(root: Path, deadline: float) -> int:
    result = root / "fairness-choice.json"
    if result.exists():
        return read_json(result)["hard_seconds"]
    config = steady(PROBE_STEPS, PROBE_START)
    reference = classic_panel(config, root)["density_based"]
    summary, details = [], []
    for seed in SEEDS:
        model, digest = load_verified(research_checkpoint(HUMAN, seed))
        for label in ("off", "60", "90", "120"):
            if time.monotonic() >= deadline:
                raise TimeoutError("fairness probe budget exhausted")
            variant = replace(config, training_seed=seed, human_fairness_enabled=label != "off",
                              max_unserved_s=90 if label == "off" else int(label))
            cases = validate(model, HUMAN, variant, root / "fairness-routes")
            identity = {"policy_seed": seed, "threshold": label, "sha256": digest}
            summary.append({**identity, **ranked_cases(cases, reference, HUMAN)})
            details.extend({**identity, **row} for row in cases)
            print(f"fairness seed={seed} threshold={label} person={summary[-1]['person_s']:.3f}", flush=True)
    write_table(root, "fairness", summary)
    write_table(root, "fairness-cases", details)
    chosen = 60 if improvement(
        [row for row in summary if row["threshold"] == "60"],
        [row for row in summary if row["threshold"] == "90"],
    ) else 90
    write_json(result, {"hard_seconds": chosen})
    print(f"chosen hard threshold: {chosen}", flush=True)
    return chosen


def reward_probe(study: str, root: Path, hard: int, deadline: float, workers: int) -> float:
    result = root / "reward-choice.json"
    if result.exists():
        return read_json(result)["vehicle_weight"]
    candidates = {
        (HUMAN, f"reward-{label}-seed{seed}"): steady(PROBE_STEPS, PROBE_START, seed, hard, weight)
        for seed in SEEDS for label, weight in (("pure", 0.0), ("mixed", 1.25))
    }
    run_stage(study, root, candidates, PROBE_STEPS, workers, deadline)
    reference = classic_panel(steady(PROBE_STEPS, PROBE_START), root)["density_based"]
    rows = []
    for (controller, name), config in candidates.items():
        path = checkpoint_dir(study, controller, name, PROBE_STEPS)
        manifest = read_json(path.parents[1] / "run.json")
        state = read_json(path / "state.json")
        summary = read_json(path.parents[1] / "summary.json")
        rows.append({
            "recipe": name, "policy_seed": config.training_seed, "vehicle_weight": config.vehicle_weight,
            "initial_weight_hash": manifest["initial_weight_hash"], "sha256": state["checksums"]["model.zip"],
            "training_elapsed_s": summary["training_elapsed_s"],
            **ranked_cases(read_json(path / "validation.json"), reference, controller),
        })
    pure = [row for row in rows if not row["vehicle_weight"]]
    mixed = [row for row in rows if row["vehicle_weight"]]
    if any(a["initial_weight_hash"] != b["initial_weight_hash"] for a, b in zip(pure, mixed, strict=True)):
        raise RuntimeError("paired reward runs started from different weights")
    chosen = 1.25 if improvement(mixed, pure) else 0.0
    write_table(root, "reward", rows)
    write_json(result, {"vehicle_weight": chosen, "hard_seconds": hard})
    print(f"chosen vehicle reward weight: {chosen}", flush=True)
    return chosen


def representative(rows: list[dict]) -> dict | None:
    eligible = [row for row in rows if not row["violations"]]
    if not eligible:
        return None
    center = median(row["score"] for row in eligible)
    return min(eligible, key=lambda row: (abs(row["score"] - center), row["policy_seed"]))


def checkpoint_row(path: Path, controller: str, seed: int, origin: str, reference) -> dict:
    state = read_json(path / "state.json")
    return {
        "controller": controller, "policy_seed": seed, "origin": origin, "step": state["step"],
        "checkpoint": str(path), "sha256": state["checksums"]["model.zip"],
        "training_slice_s": state["training_elapsed_s"], "validation_slice_s": state["validation_elapsed_s"],
        "epsilon": state["exploration_rate"], "replay_size": state["replay_size"], "updates": state["updates"],
        **ranked_cases(read_json(path / "validation.json"), reference, controller),
    }


def final_training(study: str, root: Path, hard: int, weight: float, deadline: float, workers: int) -> None:
    if (root / "selection.json").is_file():
        return
    candidates = {
        (controller, f"cpu-seed{seed}"): steady(
            FINAL_STEPS, 510, seed, hard if controller == HUMAN else 90, weight if controller == HUMAN else 0,
        )
        for seed in SEEDS for controller in CONTROLLERS
    }
    run_stage(study, root, candidates, FINAL_STEPS, workers, deadline)
    reference = classic_panel(steady(FINAL_STEPS, 510), root)["density_based"]
    rows, winners, run_stats = [], [], []
    for (controller, name), config in candidates.items():
        seed = config.training_seed
        final = checkpoint_dir(study, controller, name, FINAL_STEPS)
        run = final.parents[1]
        summary = read_json(run / "summary.json")
        new_rows = [
            checkpoint_row(path, controller, seed, "100k", reference)
            for path in sorted(final.parent.glob("step-*"))
        ]
        if [row["step"] for row in new_rows] != list(range(10_000, FINAL_STEPS + 1, 10_000)):
            raise RuntimeError(f"missing final checkpoints in {run}")
        for row in new_rows:
            step = row["step"]
            expected_eps = max(0.1, 1.0 - 0.9 * step / 50_000)
            if (abs(row["epsilon"] - expected_eps) > 1e-8
                    or row["replay_size"] != min(step, config.buffer_size)
                    or row["updates"] != (step - config.learning_starts) // config.train_freq):
                raise RuntimeError(f"unexpected DQN schedule or replay state at {row['checkpoint']}")
        if summary["steps"] != FINAL_STEPS or not set(summary["traffic_seeds"]) <= set(range(1000, 2000)):
            raise RuntimeError(f"invalid training seed/step record in {run}")
        old = checkpoint_row(research_checkpoint(controller, seed), controller, seed, "research", reference)
        best_new = min(new_rows, key=order)
        winner = min((best_new, old), key=order)
        winners.append(winner)
        rows.extend([*new_rows, old])
        run_stats.append({"controller": controller, "policy_seed": seed, "run": str(run),
                          "best_new": best_new, "research": old, "winner": winner,
                          **{key: value for key, value in summary.items() if key != "best_validation"}})
        notes = run / "experiment_notes.md"
        with notes.open("a", encoding="utf-8") as stream:
            log = root / f"{controller}-{name}-{FINAL_STEPS}.log"
            warnings = sum("emergency braking" in line for line in log.read_text().splitlines())
            stream.write(
                f"\n## Fixed-protocol selection\n\n"
                f"- Experiment {study}-{name}; development traffic seeds 510–524; held panel 580–594.\n"
                f"- Best new checkpoint {best_new['step']}, composite {best_new['score']:.6f}, "
                f"SHA-256 `{best_new['sha256']}`; chosen origin {winner['origin']} and step {winner['step']}.\n"
                f"- SUMO emergency-braking warnings {warnings}. Signal safety rejects invalid states.\n"
                f"- Run JSON records schema, reward, optimizer, software and fairness. The final study "
                f"checkpoint table records all ten validations; episode/learning CSV files preserve their curves.\n"
                f"- Reproduce in a separate study: `python -m reinforcement_learning.training.final_study "
                f"all --study <new-id> --budget-minutes 140`. One simulated junction and assumed occupancies.\n"
            )
    write_table(root, "checkpoints", rows)
    write_table(root, "runs", run_stats)
    write_json(root / "selection.json", {
        "winners": winners,
        "representatives": {controller: representative([r for r in winners if r["controller"] == controller])
                            for controller in CONTROLLERS},
    })


class CpuPolicy:
    def __init__(self, model: DQN):
        self.model = model

    def predict(self, observation) -> int:
        action, _ = self.model.predict(np.asarray(observation, dtype=np.float32), deterministic=True)
        return int(action.item())


class CpuLoader:
    def load(self, card: ModelCard, model_path: Path) -> CpuPolicy:
        if sha256(model_path) != card.training["model_sha256"]:
            raise ValueError(f"model card SHA-256 mismatch: {model_path}")
        return CpuPolicy(DQN.load(model_path, device="cpu"))


def verify_live(directory: Path, card: ModelCard, controller: str, config: TrainingConfig, cases, routes: Path):
    loader = CpuLoader()
    model = loader.load(card, directory / card.model_file)
    observation = np.zeros(card.training["observation_size"], dtype=np.float32)
    if model.model.device.type != "cpu" or model.predict(observation) != model.predict(observation):
        raise RuntimeError(f"invalid CPU inference for {controller}")
    checked = []
    for name in ("public_transport_heavy", "unbalanced_traffic", "ambulance_emergency"):
        target = next(row for row in cases if row["scenario"] == name)
        seed = target["traffic_seed"]
        scenario = get_scenario(name).with_overrides(
            seed=seed, duration_s=config.duration_s, **validation_overrides(config, name, seed),
        )
        live = LearnedPolicyController.from_directory(directory, loader, fairness=fairness_config(controller, config))
        settings = build_settings(scenario, routes, connect_retry_interval_s=0.025)
        with ControlledSession(settings, live, EmergencyPriorityConfig(enabled=config.ambulance_priority),
                               planned_demand(scenario)) as session:
            state = session.start()
            while state.time_s < config.duration_s:
                state = session.step()
            report = session.report().to_dict()
            report["run"]["wall_clock_s"] = None
            if (report != target["metrics"] or session.switches != target["green_switches"]
                    or len(session.fairness_interventions) != target["fairness_interventions"]):
                raise RuntimeError(f"Gym and local inference disagree for {controller}/{name}/{seed}")
        checked.append({"scenario": name, "traffic_seed": seed})
    return checked


def config_for(path: Path, panel: int) -> TrainingConfig:
    config = read_json(path.parents[1] / "run.json")["config"]
    return replace(TrainingConfig(**config), validation_seed_start=panel)


def publish_final(study, root, row, cases) -> dict:
    controller = row["controller"]
    path = Path(row["checkpoint"])
    run = MODELS_ROOT / controller / "final" / study
    run.mkdir(parents=True, exist_ok=True)
    manifest = read_json(path.parents[1] / "run.json")
    steps = [row for folder in sorted(path.parent.glob("step-*")) if folder <= path
             for row in read_json(folder / "steps.json")]
    manifest["purpose"] = "final"
    record = publish_model(run.parent, study, path, manifest, steps)
    if record["sha256"] != row["sha256"]:
        raise ValueError(f"published SHA-256 differs from frozen selection for {controller}")
    card = ModelCard.load(run)
    config = config_for(path, HOLDOUT_START)
    parity = verify_live(run, card, controller, config, cases, root / "holdout-routes")
    replace(card, training={
        **card.training, "study": study,
        "selection": {"origin": row["origin"], "checkpoint": str(path.relative_to(MODELS_ROOT)),
                      "development_panel": "510–524", "score": row["score"], "tolerances": row["margins"]},
        "independent_validation": cases, "local_inference_parity": parity,
    }).save(run)
    return {"controller": controller, "directory": str(run), "bytes": (run / card.model_file).stat().st_size,
            "sha256": record["sha256"], "policy_seed": row["policy_seed"], "step": row["step"], "parity": parity}


def independent(study: str, root: Path, deadline: float) -> None:
    if (root / "artifacts.json").is_file():
        return
    selection = read_json(root / "selection.json")
    classics = classic_panel(steady(FINAL_STEPS, HOLDOUT_START), root)
    reference = classics["density_based"]
    summaries = [{"controller": controller, "role": "classic", **ranked_cases(rows, reference, controller)}
                 for controller, rows in classics.items()]
    details = [{"controller": controller, "role": "classic", **row}
               for controller, rows in classics.items() for row in rows]
    cache, artifacts = {}, []
    development = read_json(root / "runs.json")
    for run in development:
        controller, seed = run["controller"], run["policy_seed"]
        for role, row in (("selected", run["winner"]), ("100k_best", run["best_new"]),
                          ("research", run["research"])):
            path = Path(row["checkpoint"])
            if path not in cache:
                if time.monotonic() >= deadline:
                    raise TimeoutError("independent validation budget reached")
                model, digest = load_verified(path)
                if digest != row["sha256"]:
                    raise ValueError("frozen checkpoint checksum changed")
                cache[path] = validate(model, controller, config_for(path, HOLDOUT_START), root / "holdout-routes")
            cases = cache[path]
            identity = {"controller": controller, "policy_seed": seed, "role": role,
                        "step": row["step"], "origin": row["origin"], "sha256": row["sha256"]}
            summaries.append({**identity, **ranked_cases(cases, reference, controller)})
            details.extend({**identity, **case} for case in cases)
        print(f"independent {controller} seed={seed}", flush=True)
    for controller, row in selection["representatives"].items():
        if row is not None:
            artifacts.append(publish_final(study, root, row, cache[Path(row["checkpoint"])]))
    write_table(root, "independent", summaries)
    write_table(root, "independent-cases", details)
    write_json(root / "artifacts.json", artifacts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("fairness", "reward", "all"))
    parser.add_argument("--study", required=True)
    parser.add_argument("--budget-minutes", type=float, default=10)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.study) or args.study == RESEARCH_STUDY:
        parser.error("use a distinct study name containing letters, digits, underscores or hyphens")
    if not 0 < args.budget_minutes <= 150:
        parser.error("budget must be within (0, 150] minutes")
    root = PROJECT_ROOT / ".local-tools" / args.study
    root.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    deadline = time.monotonic() + args.budget_minutes * 60
    hard = fairness_probe(root, deadline)
    if args.stage == "fairness":
        return
    weight = reward_probe(args.study, root, hard, deadline, args.workers)
    if args.stage == "all":
        final_training(args.study, root, hard, weight, deadline, args.workers)
        independent(args.study, root, deadline)


if __name__ == "__main__":
    main()
