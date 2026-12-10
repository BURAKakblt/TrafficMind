"""Budgeted successive halving for the paired TrafficMind DQN study."""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, replace
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from threading import Event

from reinforcement_learning.training.config import MODEL_PROFILES, TrainingConfig
from reinforcement_learning.training.environment import validation_overrides
from reinforcement_learning.training.records import mean_metric, read_json, write_json, write_table
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.learned import MODELS_ROOT, PROJECT_ROOT
from simulation.controllers.registry import create_controller
from simulation.controllers.runner import ControlledSession
from simulation.scenarios import build_settings, get_scenario, planned_demand

SCREEN_STEPS = 10_000
PROMOTED_STEPS = 30_000
RECIPES = {
    "reference": {},
    "steady": {"gamma": 0.97, "target_update_interval": 2000, "exploration_fraction": 0.5,
               "exploration_final_eps": 0.1},
    "compact": {"net_arch": (32, 32), "learning_rate": 0.0001, "gamma": 0.995,
                "target_update_interval": 500, "batch_size": 32, "buffer_size": 25000},
}
RECIPES["steady-v2"] = {**RECIPES["steady"], "observation_version": 2}
ABLATIONS = {
    "vehicle-reward": {"human_reward": "vehicle", "fairness_weight": 0.0, "human_fairness_enabled": False},
    "person-only": {"fairness_weight": 0.0, "human_fairness_enabled": False},
    "soft-half": {"fairness_weight": 0.5, "human_fairness_enabled": False},
    "soft-only": {"human_fairness_enabled": False},
    "mixed": {"vehicle_weight": 1.25},
}

METRICS = {
    "vehicle_s": ("waiting", "mean_vehicle_waiting_s"),
    "person_s": ("waiting", "mean_person_waiting_s"),
    "p95_s": ("fairness", "p95_vehicle_waiting_s"),
    "max_s": ("fairness", "max_vehicle_waiting_s"),
    "over_90_share": ("fairness", "share_over_threshold"),
    "demand_vehicle_s": ("demand", "mean_demand_delay_vehicle_s"),
    "demand_person_s": ("demand", "mean_demand_delay_person_s"),
    "blocked_vehicle_s": ("demand", "blocked_vehicle_seconds"),
    "blocked_vehicles": ("demand", "blocked_at_end_vehicles"),
    "entry_vehicle_s": ("demand", "insertion_delay_vehicle_s"),
    "entry_person_s": ("demand", "insertion_delay_person_s"),
    "crossed_vehicles": ("throughput", "crossed_vehicles"),
    "crossed_passengers": ("throughput", "crossed_passengers"),
    "ambulance_s": ("emergency", "total_ambulance_waiting_s"),
    "mean_queue_vehicles": ("queue", "mean_queue_vehicles"),
}


def study_config(validation_seed_start: int = 510) -> TrainingConfig:
    return TrainingConfig(
        total_steps=PROMOTED_STEPS, checkpoint_interval=SCREEN_STEPS,
        validation_seed_start=validation_seed_start, validation_repeats=3, validation_stress=True, fast_start=True,
    )


def configurations() -> dict[tuple[str, str], TrainingConfig]:
    base = study_config()
    candidates = {(controller, name): replace(base, **settings)
                  for controller in MODEL_PROFILES for name, settings in RECIPES.items()}
    candidates.update({
        ("human_centric_dqn", name): replace(base, **(RECIPES["steady-v2"] | settings))
        for name, settings in ABLATIONS.items()
    })
    return candidates


def metrics_for(rows: list[dict]) -> dict:
    def direction_gap(row):
        waits = [v for v in row["metrics"]["fairness"]["mean_vehicle_waiting_by_approach"].values() if v is not None]
        return max(waits) - min(waits) if waits else 0.0

    result = {name: mean_metric(rows, *key) for name, key in METRICS.items()}
    result.update(
        direction_gap_s=fmean(map(direction_gap, rows)),
        green_switches=fmean(row["green_switches"] for row in rows),
        fairness_interventions=fmean(row["fairness_interventions"] for row in rows),
    )
    return result


def rank(metrics: dict, baseline: dict, controller: str) -> dict:
    margins = {
        "throughput": max(0, 0.95 - metrics["crossed_vehicles"] / baseline["crossed_vehicles"]),
        "p95": max(0, metrics["p95_s"] / max(baseline["p95_s"], 1) - 1.25),
        "max": max(0, metrics["max_s"] / max(baseline["max_s"], 1) - 1.35),
        "ambulance": max(0, (metrics["ambulance_s"] - baseline["ambulance_s"] - 10) / 10),
    }
    suffix = "vehicle_s" if controller == "standard_dqn" else "person_s"
    return {
        "violations": sum(value > 0 for value in margins.values()),
        "excess": sum(margins.values()),
        "margins": margins,
        "score": (metrics[suffix] + metrics["demand_" + suffix]) / 2,
    }


def order(row: dict) -> tuple:
    return row["violations"], row["excess"], row["score"], row["p95_s"], row["green_switches"]


def classic_panel(config: TrainingConfig, root: Path) -> dict[str, list[dict]]:
    target = root / f"classic-{config.validation_seed_start}.json"
    if target.is_file():
        return read_json(target)
    report = {}
    for id_ in ("fixed_time", "density_based"):
        rows = []
        for scenario, seed in config.validation_cases():
            case = get_scenario(scenario).with_overrides(
                seed=seed, duration_s=config.duration_s, **validation_overrides(config, scenario, seed),
            )
            settings = build_settings(case, root / "routes", connect_retry_interval_s=0.025)
            priority = EmergencyPriorityConfig(enabled=config.ambulance_priority)
            with ControlledSession(settings, create_controller(id_), priority, planned_demand(case)) as session:
                snapshot = session.start()
                while snapshot.time_s < config.duration_s:
                    snapshot = session.step()
                rows.append({
                    "scenario": scenario, "traffic_seed": seed, "demand_fingerprint": case.fingerprint(),
                    "metrics": session.report().to_dict(), "green_switches": session.switches,
                    "fairness_interventions": 0,
                })
        report[id_] = rows
    write_json(target, report)
    return report


def checkpoint_dir(study: str, controller: str, name: str, step: int) -> Path:
    return MODELS_ROOT / controller / "training_runs" / f"{study}-{name}" / "checkpoints" / f"step-{step:09d}"


def run_case(study: str, root: Path, controller: str, name: str, config: TrainingConfig, step: int,
             deadline: float, stop: Event) -> dict:
    tag = f"{controller}-{name}-{step}"
    destination = checkpoint_dir(study, controller, name, step)
    if stop.is_set() or time.monotonic() >= deadline:
        return {"tag": tag, "status": "not_started_budget", "path": str(destination)}
    config_path = root / f"{controller}-{name}.json"
    if config_path.is_file():
        if read_json(config_path) != json.loads(json.dumps(asdict(config))):
            raise ValueError(f"configuration changed for {config_path}")
    else:
        write_json(config_path, asdict(config))
    if destination.is_dir():
        return {"tag": tag, "status": "reused", "path": str(destination)}
    run = destination.parents[1]
    command = [
        sys.executable, "-m", "reinforcement_learning.training.train", "--purpose", "training_runs",
        "--model", controller, "--config", str(config_path), "--run-name", f"{study}-{name}",
        "--stop-after", str(step),
    ]
    if (run / "run.json").is_file():
        command.append("--resume")
    log = root / f"{tag}.log"
    started = time.perf_counter()
    timed_out = False
    with log.open("a") as stream:
        process = subprocess.Popen(command, cwd=PROJECT_ROOT, stdout=stream, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        while process.poll() is None:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or stop.is_set():
                timed_out = True
                try:
                    os.killpg(process.pid, signal.SIGINT)
                    process.wait(timeout=5)
                except ProcessLookupError:
                    pass
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                process.wait()
                break
            try:
                process.wait(timeout=min(1, remaining))
            except subprocess.TimeoutExpired:
                continue
    return {
        "tag": tag, "status": "budget_or_interrupt" if timed_out else (
            "success" if process.returncode == 0 else "failed"
        ),
        "exit_code": process.returncode, "wall_s": time.perf_counter() - started,
        "path": str(destination), "log": str(log), "command": command,
    }


def run_stage(study: str, root: Path, candidates: dict, step: int, workers: int, deadline: float) -> None:
    stop = Event()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(run_case, study, root, controller, name, cfg, step, deadline, stop)
                for (controller, name), cfg in candidates.items()]
        try:
            for task in as_completed(jobs):
                attempt = task.result()
                attempt["utc"] = datetime.now(timezone.utc).isoformat()
                with (root / "attempts.jsonl").open("a", encoding="utf-8") as stream:
                    stream.write(json.dumps(attempt) + "\n")
                print(attempt["tag"], attempt["status"], round(attempt.get("wall_s", 0), 1), flush=True)
        except BaseException:
            stop.set()
            raise


def summarize(study: str, root: Path, candidates: dict, maximum: int, classic: dict,
              *, table_name: str | None = None) -> list[dict]:
    result = []
    baseline = metrics_for(classic["density_based"])
    fingerprints = {(row["scenario"], row["traffic_seed"]): row["demand_fingerprint"] for row in classic["density_based"]}
    for (controller, name), config in candidates.items():
        for step in range(SCREEN_STEPS, maximum + 1, SCREEN_STEPS):
            path = checkpoint_dir(study, controller, name, step)
            if not path.is_dir():
                continue
            rows = read_json(path / "validation.json")
            if {(row["scenario"], row["traffic_seed"]): row["demand_fingerprint"] for row in rows} != fingerprints:
                raise RuntimeError(f"validation demand mismatch: {path}")
            values = metrics_for(rows)
            stats = read_json(path / "state.json")
            n = 44 if controller == "human_centric_dqn" else 36
            sizes = (n + (3 if config.observation_version == 2 else 0), *config.net_arch, 3)
            result.append({
                "controller": controller, "recipe": name, "step": step, "checkpoint": str(path),
                "section_s": stats["training_elapsed_s"], "rss_mib": stats["trainer_peak_rss_mib"],
                "parameter_count": sum((left + 1) * right for left, right in zip(sizes, sizes[1:])),
                "profile": config.profile(controller), "policy_seed": config.training_seed,
                **values, **rank(values, baseline, controller),
            })
            run = path.parents[1]
            write_table(run, f"validation-{step}", rows)
            note = run / "experiment_notes.md"
            if not note.is_file():
                manifest = read_json(run / "run.json")
                note.write_text(
                    f"# {study}-{name} · {controller}\n\n"
                    f"Checkpoint {step:,} adım. {config.profile(controller)}; seed {config.training_seed}; "
                    f"ağ {config.net_arch}; eğitim dilimi {stats['training_elapsed_s']:.2f} s.\n\n"
                    f"Doğrulama {len(rows)} koşu. Skor {result[-1]['score']:.3f}; "
                    f"tolerans ihlali {result[-1]['violations']}; model SHA-256 "
                    f"{stats['checksums']['model.zip']}.\n\n"
                    f"Ödül {manifest['reward']}; adalet {manifest['fairness']}. "
                    "Ham eğitim kayıtları checkpoint dizininde, sürümler ve hiperparametreler run.json dosyasında.\n",
                    encoding="utf-8",
                )
    write_table(root, table_name or f"candidates-{maximum}", result)
    return result


def shared_recipe(rows: list[dict]) -> str:
    sums = Counter()
    worst = Counter()
    for controller in MODEL_PROFILES:
        available = sorted((row for row in rows if row["controller"] == controller and row["recipe"] in RECIPES),
                           key=order)
        if len(available) != len(RECIPES):
            raise RuntimeError(f"missing symmetrical Stage A trials for {controller}")
        for index, row in enumerate(available):
            sums[row["recipe"]] += index
            worst[row["recipe"]] = max(worst[row["recipe"]], index)
    return min(sums, key=lambda recipe: (sums[recipe], worst[recipe], recipe))


def confirm(study: str, root: Path, candidates: dict, deadline: float) -> None:
    """Open the independent panel only after the development selection is locked."""
    import torch
    import numpy as np
    from stable_baselines3 import DQN
    from reinforcement_learning.training.environment import fairness_config
    from reinforcement_learning.training.records import validate
    from reinforcement_learning.training.train import publish_model, sha256
    from simulation.controllers.learned import LearnedPolicyController, ModelCard

    torch.set_num_threads(1)
    selected = read_json(root / "selection.json")
    promoted_rows = read_json(root / f"candidates-{PROMOTED_STEPS}.json")
    human_late = next(row for row in promoted_rows if row["controller"] == "human_centric_dqn"
                      and row["step"] == PROMOTED_STEPS)
    if (selected["human_centric_dqn"]["step"] < PROMOTED_STEPS and human_late["margins"]["p95"] > 0
            and time.monotonic() < deadline):
        # Diagnostic follow-up to the observed P95 overshoot. Keep the selection frozen.
        id_ = "human_centric_dqn"
        recipe = human_late["recipe"]
        config = candidates[id_, recipe]
        path = checkpoint_dir(study, id_, recipe, PROMOTED_STEPS)
        original = read_json(path / "validation.json")
        model = DQN.load(path / "model.zip", device="cpu")
        adjusted = validate(model, id_, replace(config, max_unserved_s=60), root / "fairness-routes")
        if [(row["traffic_seed"], row["demand_fingerprint"]) for row in original] != [
            (row["traffic_seed"], row["demand_fingerprint"]) for row in adjusted
        ]:
            raise RuntimeError("late guard probe demand changed")
        baseline = metrics_for(classic_panel(config, root)["density_based"])
        late = []
        for threshold, trials in ((90, original), (60, adjusted)):
            computed = metrics_for(trials)
            late.append({"step": PROMOTED_STEPS, "max_unserved_s": threshold,
                         **computed, **rank(computed, baseline, id_)})
        write_table(root, "late-fairness-probe", late)
    independent = study_config(560)
    confirmation_baselines = classic_panel(independent, root)
    expected = {(row["scenario"], row["traffic_seed"]): row["demand_fingerprint"]
                for row in confirmation_baselines["density_based"]}
    summary = []
    detailed = []
    for controller, cases in confirmation_baselines.items():
        summary.append({"controller": controller, **metrics_for(cases)})
        detailed.extend({"controller": controller, **case} for case in cases)
    for controller, winner in selected.items():
        if time.monotonic() >= deadline:
            raise TimeoutError("confirmation time budget reached")
        config = candidates[(controller, winner["recipe"])]
        checkpoint = checkpoint_dir(study, controller, winner["recipe"], winner["step"])
        run = checkpoint.parents[1]
        manifest = read_json(run / "run.json")
        data = read_json(run / "steps.json")[:winner["step"]]
        card = publish_model(run, "selected-validation", checkpoint, manifest, data)
        model_file = run / card["model"]
        original_digest = read_json(checkpoint / "state.json")["checksums"]["model.zip"]
        if not sha256(model_file) == card["sha256"] == original_digest:
            raise ValueError(f"selected model SHA mismatch: {model_file}")
        model = DQN.load(model_file, device="cpu")
        reports = validate(model, controller, replace(config, validation_seed_start=560), root / "confirmation-routes")
        actual = {(row["scenario"], row["traffic_seed"]): row["demand_fingerprint"] for row in reports}
        if actual != expected:
            raise RuntimeError(f"independent panel demand mismatch: {controller}")
        target = next(row for row in reports if row["scenario"] == "ambulance_emergency")
        validation = replace(config, validation_seed_start=560)
        scenario = get_scenario(target["scenario"]).with_overrides(
            seed=target["traffic_seed"], duration_s=config.duration_s,
            **validation_overrides(validation, target["scenario"], target["traffic_seed"]),
        )

        class GreedyPolicy:
            def predict(self, observation):
                action, _ = model.predict(np.asarray(observation, dtype=np.float32), deterministic=True)
                return int(action.item())

        live_controller = LearnedPolicyController(
            GreedyPolicy(), ModelCard.load(model_file.parent), fairness=fairness_config(controller, config),
        )
        settings = build_settings(scenario, root / "confirmation-routes", connect_retry_interval_s=0.025)
        with ControlledSession(settings, live_controller, EmergencyPriorityConfig(enabled=config.ambulance_priority),
                               planned_demand(scenario)) as session:
            state = session.start()
            while state.time_s < config.duration_s:
                state = session.step()
            live_report = session.report().to_dict()
            live_report["run"]["wall_clock_s"] = None
            if (live_report != target["metrics"] or session.switches != target["green_switches"]
                    or len(session.fairness_interventions) != target["fairness_interventions"]):
                raise RuntimeError(f"Gym/live validation mismatch for {controller}")
        model_card = ModelCard.load(model_file.parent)
        replace(model_card, training={
            **model_card.training,
            "study": study,
            "selection": {"panel": "510–524", "recipe": winner["recipe"], "score": winner["score"],
                          "guardrail_margins": winner["margins"]},
            "independent_validation": reports,
        }).save(model_file.parent)
        summary.append({
            "controller": controller, "step": winner["step"], "recipe": winner["recipe"],
            "sha256": card["sha256"], "artifact": str(model_file), "gym_live_parity": True, **metrics_for(reports),
        })
        detailed.extend({"controller": controller, **case} for case in reports)
        print(f"{controller} independent validation completed", flush=True)
    write_table(root, "confirmation", summary)
    write_table(root, "confirmation-cases", detailed)

    replicas = []
    for controller, winner in selected.items():
        for seed in (21, 42):
            name = f"{winner['recipe']}-seed{seed}"
            path = checkpoint_dir(study, controller, name, winner["step"])
            if not path.is_dir() or time.monotonic() >= deadline:
                continue
            config = replace(candidates[(controller, winner["recipe"])], training_seed=seed, validation_seed_start=560)
            state = read_json(path / "state.json")
            model_path = path / "model.zip"
            if sha256(model_path) != state["checksums"]["model.zip"]:
                raise ValueError(f"replicate model SHA mismatch: {model_path}")
            model = DQN.load(model_path, device="cpu")
            reports = validate(model, controller, config, root / "confirmation-routes")
            demand = {(row["scenario"], row["traffic_seed"]): row["demand_fingerprint"] for row in reports}
            if demand != expected:
                raise RuntimeError(f"replicate confirmation demand mismatch: {controller} seed {seed}")
            replicas.append({"controller": controller, "step": winner["step"], "policy_seed": seed,
                             "sha256": state["checksums"]["model.zip"], "cases": reports, **metrics_for(reports)})
    write_table(root, "confirmation-replicates", replicas)

    # Keep the checkpoint fixed. Vary the runtime guard on the development panel only.
    controller = "human_centric_dqn"
    winner = selected[controller]
    config = candidates[(controller, winner["recipe"])]
    path = checkpoint_dir(study, controller, winner["recipe"], winner["step"])
    model = DQN.load(path / "model.zip", device="cpu")
    probes, details = [], []
    expected = {(row["scenario"], row["traffic_seed"]): row["demand_fingerprint"]
                for row in classic_panel(config, root)["density_based"]}
    for label, threshold in (("off", 90), ("60", 60), ("90", 90), ("120", 120)):
        if time.monotonic() >= deadline:
            print("fairness probe time budget reached", flush=True)
            break
        variant = replace(config, human_fairness_enabled=label != "off", max_unserved_s=threshold)
        reports = validate(model, controller, variant, root / "fairness-routes")
        actual = {(row["scenario"], row["traffic_seed"]): row["demand_fingerprint"] for row in reports}
        if actual != expected:
            raise RuntimeError(f"fairness probe demand mismatch: {label}")
        if label == "90" and reports != read_json(path / "validation.json"):
            raise RuntimeError("reloaded 90 s guard run differs from original checkpoint validation")
        probes.append({"max_unserved_s": label, **metrics_for(reports)})
        details.extend({"max_unserved_s": label, **case} for case in reports)
    write_table(root, "fairness-probe", probes)
    write_table(root, "fairness-probe-cases", details)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("screen", "promote", "replicate", "confirm"))
    parser.add_argument("--study", required=True)
    parser.add_argument("--workers", type=int, choices=(1, 2), default=2)
    parser.add_argument("--budget-minutes", type=float, default=45)
    parser.add_argument("--replicate-steps", type=int, choices=(SCREEN_STEPS, PROMOTED_STEPS), default=PROMOTED_STEPS)
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.study):
        parser.error("--study may contain letters, numbers, underscores and hyphens")
    if not 0 < args.budget_minutes <= 90:
        parser.error("--budget-minutes must be within (0, 90]")
    deadline = time.monotonic() + 60 * args.budget_minutes
    root = PROJECT_ROOT / ".local-tools" / args.study
    root.mkdir(parents=True, exist_ok=True)
    config = study_config()
    candidates = configurations()
    if args.stage == "confirm":
        confirm(args.study, root, candidates, deadline)
        return
    classic = classic_panel(config, root)
    if args.stage == "screen":
        run_stage(args.study, root, candidates, SCREEN_STEPS, args.workers, deadline)
        rows = summarize(args.study, root, candidates, SCREEN_STEPS, classic)
        recipe = shared_recipe(rows)
        write_json(root / "promotion.json", {"recipe": recipe})
        print("promoted:", recipe, flush=True)
    else:
        recipe = read_json(root / "promotion.json")["recipe"]
        if args.stage == "promote":
            promoted = {(controller, recipe): candidates[(controller, recipe)] for controller in MODEL_PROFILES}
            run_stage(args.study, root, promoted, PROMOTED_STEPS, args.workers, deadline)
            rows = summarize(args.study, root, promoted, PROMOTED_STEPS, classic)
            selected = {controller: min((r for r in rows if r["controller"] == controller), key=order)
                        for controller in MODEL_PROFILES}
            write_json(root / "selection.json", selected)
        else:
            replica = {(controller, f"{recipe}-seed{seed}"): replace(candidates[(controller, recipe)], training_seed=seed)
                       for controller in MODEL_PROFILES for seed in (21, 42)}
            run_stage(args.study, root, replica, args.replicate_steps, args.workers, deadline)
            summaries = summarize(
                args.study, root, replica, args.replicate_steps, classic, table_name="replicate-candidates",
            )
            write_json(root / "replicate.json", summaries)


if __name__ == "__main__":
    main()
