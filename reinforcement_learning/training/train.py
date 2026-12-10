"""Train and validate the two TrafficMind DQN profiles on CPU."""

from __future__ import annotations

import argparse
import hashlib
import json
import pickle
import random
import re
import resource
import shutil
import sys
import time
from collections import Counter
from dataclasses import asdict, replace
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch
from stable_baselines3 import DQN
from stable_baselines3.common.logger import configure
from stable_baselines3.common.vec_env import DummyVecEnv

from experiments.provenance import collect
from reinforcement_learning.training.config import MODEL_PROFILES, TrainingConfig
from reinforcement_learning.training.environment import ScenarioMixEnv, fairness_config, objective
from reinforcement_learning.training.records import TrainingTrace, mean_metric, read_json, validate, write_json, write_table
from simulation.controllers.learned import MODELS_ROOT, ModelCard
from simulation.environment import ACTION_SPACE_ID, get_schema


class BudgetDQN(DQN):
    """Keep the SB3 exploration schedule anchored across learn() segments."""

    training_budget: int | None = None

    def _update_current_progress_remaining(self, num_timesteps: int, total_timesteps: int) -> None:
        super()._update_current_progress_remaining(num_timesteps, self.training_budget or total_timesteps)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def weight_hash(model: DQN) -> str:
    result = hashlib.sha256()
    for tensor in model.q_net.state_dict().values():
        if not torch.isfinite(tensor).all():
            raise RuntimeError("non-finite DQN weights")
        result.update(tensor.detach().cpu().numpy().tobytes())
    return result.hexdigest()


def create_model(config: TrainingConfig, env: DummyVecEnv) -> BudgetDQN:
    model = BudgetDQN(
        "MlpPolicy", env, device="cpu", seed=config.training_seed,
        policy_kwargs={"net_arch": list(config.net_arch)},
        learning_rate=config.learning_rate, buffer_size=config.buffer_size,
        batch_size=config.batch_size, gamma=config.gamma, learning_starts=config.learning_starts,
        train_freq=config.train_freq, gradient_steps=config.gradient_steps,
        target_update_interval=config.target_update_interval,
        exploration_initial_eps=config.exploration_initial_eps,
        exploration_final_eps=config.exploration_final_eps,
        exploration_fraction=config.exploration_fraction,
    )
    model.training_budget = config.total_steps
    return model


def rng_state(model: DQN) -> dict:
    return {
        "python": random.getstate(),
        "numpy": np.random.get_state(),
        "torch": torch.get_rng_state(),
        "action_space": model.action_space.np_random.bit_generator.state,
    }


def restore_rng(state: dict, model: DQN) -> None:
    random.setstate(state["python"])
    np.random.set_state(state["numpy"])
    torch.set_rng_state(state["torch"])
    model.action_space.np_random.bit_generator.state = state["action_space"]


def checkpoint(root: Path, model: BudgetDQN, state: dict, trace: TrainingTrace, validation: list[dict]) -> Path:
    target = root / f"step-{model.num_timesteps:09d}"
    with TemporaryDirectory(prefix=".writing-", dir=root) as staging:
        path = Path(staging)
        model.save(path / "model.zip")
        model.save_replay_buffer(path / "replay.pkl")
        with (path / "rng.pkl").open("wb") as stream:
            pickle.dump(rng_state(model), stream)
        for name, rows in (("steps", trace.steps), ("episodes", trace.episodes),
                           ("learning", trace.learning), ("validation", validation)):
            write_json(path / f"{name}.json", rows)
        state["checksums"] = {file.name: sha256(file) for file in path.iterdir()}
        write_json(path / "state.json", state)
        path.rename(target)
    return target


def restore(path: Path, env: ScenarioMixEnv, vec: DummyVecEnv) -> tuple[BudgetDQN, dict]:
    state = read_json(path / "state.json")
    for name, digest in state["checksums"].items():
        if sha256(path / name) != digest:
            raise ValueError(f"checkpoint checksum mismatch: {name}")
    model = BudgetDQN.load(path / "model.zip", env=vec, device="cpu", force_reset=False)
    model.load_replay_buffer(path / "replay.pkl")
    if (model.num_timesteps != state["step"] or model._n_updates != state["updates"]
            or model.replay_buffer.size() != state["replay_size"]):
        raise ValueError("checkpoint counters do not match the saved model and replay buffer")
    env.episode_index = state["episode_index"] - 1
    observation = vec.reset()[0]
    for action in state["episode_actions"]:
        observation, _, terminated, truncated, _ = env.step(action)
        if terminated or truncated:
            raise RuntimeError("checkpoint episode ended while rebuilding SUMO state")
    np.testing.assert_array_equal(observation, model._last_obs[0], err_msg="reconstructed SUMO observation differs")
    with (path / "rng.pkl").open("rb") as stream:
        restore_rng(pickle.load(stream), model)
    return model, state


def publish_model(run: Path, name: str, path: Path, manifest: dict, training_steps: list[dict]) -> dict:
    directory = run / name
    directory.mkdir(exist_ok=True)
    file = directory / "model.zip"
    shutil.copyfile(path / "model.zip", file)
    state = read_json(path / "state.json")
    controller_id = manifest["controller_id"]
    profile = manifest.get("observation_profile", MODEL_PROFILES[controller_id])
    model = DQN.load(file, device="cpu")
    sample = np.zeros(get_schema(profile).size, dtype=np.float32)
    action, _ = model.predict(sample, deterministic=True)
    repeated, _ = model.predict(sample, deterministic=True)
    if (model.device.type != "cpu" or model.observation_space.shape != sample.shape
            or model.action_space.n != 3 or action.item() not in range(3) or not np.array_equal(action, repeated)):
        raise RuntimeError("saved CPU DQN did not pass the inference contract")
    card = ModelCard(
        controller_id=controller_id, algorithm="DQN", observation_profile=profile,
        observation_schema_id=get_schema(profile).schema_id, action_space_id=ACTION_SPACE_ID,
        model_file=file.name, framework="stable-baselines3",
        decision_interval_s=manifest["config"]["decision_interval_s"],
        created_at=datetime.now(timezone.utc).isoformat(),
        training={
            "purpose": manifest["purpose"], "framework_version": manifest["versions"]["stable-baselines3"],
            "observation_size": sample.size, "action_size": 3, "policy": "MlpPolicy", "device": "cpu",
            "training_seed": manifest["config"]["training_seed"], "steps": state["step"],
            "traffic_seeds": sorted({row["traffic_seed"] for row in training_steps}),
            "scenario_steps": dict(Counter(row["scenario"] for row in training_steps)),
            "model_sha256": sha256(file), "hyperparameters": manifest["config"],
            "reward": manifest["reward"], "fairness": manifest["fairness"],
            "validation": read_json(path / "validation.json"), "validation_score": state["validation_score"],
            "versions": manifest["versions"], "environment": manifest["environment"],
        },
    )
    card.save(directory)
    ModelCard.load(directory).validate(profile, manifest["config"]["decision_interval_s"])
    return {"step": state["step"], "sha256": card.training["model_sha256"],
            "validation_score": state["validation_score"], "model": str(file.relative_to(run))}


def finish(run: Path, paths: list[Path], manifest: dict) -> dict:
    states = [read_json(path / "state.json") for path in paths]
    final = states[-1]
    last_path = paths[-1]
    trained = [(path, state) for path, state in zip(paths, states) if state["updates"] > 0]
    if not trained:
        raise RuntimeError("no validation checkpoint contains trained weights")
    best_path, best_state = min(trained, key=lambda item: item[1]["validation_score"])
    tables = {
        name: [row for path in paths for row in read_json(path / f"{name}.json")]
        for name in ("steps", "episodes", "learning")
    }
    tables["validation"] = [
        {"step": state["step"], **row}
        for path, state in zip(paths, states) for row in read_json(path / "validation.json")
    ]
    for name, rows in tables.items():
        write_table(run, name, rows)
    if len(tables["steps"]) != final["step"] or final["step"] != manifest["config"]["total_steps"]:
        raise RuntimeError("training trace and budget disagree")
    if final["weight_hash"] == manifest["initial_weight_hash"] or not final["updates"]:
        raise RuntimeError("training did not update DQN weights")
    duration = sum(state["training_elapsed_s"] for state in states)
    selection_key = manifest["selection_key"]
    losses = [row["loss"] for row in tables["learning"] if row["loss"] is not None]
    validation = read_json(best_path / "validation.json")
    best = publish_model(run, "best", best_path, manifest, tables["steps"][:best_state["step"]])
    last = publish_model(run, "last", last_path, manifest, tables["steps"])
    trace_episodes = tables["episodes"]
    training_metrics = {
        group + "." + key: mean_metric(trace_episodes, group, key)
        for group, keys in {
            "waiting": ("mean_vehicle_waiting_s", "mean_person_waiting_s"),
            "fairness": ("p95_vehicle_waiting_s", "max_vehicle_waiting_s"),
            "emergency": ("total_ambulance_waiting_s",),
            "throughput": ("crossed_vehicles", "crossed_passengers"),
            "demand": ("blocked_at_end_vehicles", "blocked_vehicle_seconds"),
        }.items() for key in keys
    }
    summary = {
        "controller_id": manifest["controller_id"], "purpose": manifest["purpose"], "steps": final["step"],
        "completed_episodes": final["totals"]["completed_episodes"],
        "mean_episode_reward": trace_episodes[-1]["mean_episode_reward"] if trace_episodes else None,
        "partial_episode_steps": len(final["episode_actions"]),
        "scenario_steps": dict(Counter(row["scenario"] for row in tables["steps"])),
        "scenario_episodes": dict(Counter(row["scenario"] for row in trace_episodes)),
        "traffic_seeds": sorted({row["traffic_seed"] for row in tables["steps"]}),
        "updates": final["updates"], "replay_size": final["replay_size"],
        "loss": {"first": losses[0], "last": losses[-1], "min": min(losses), "max": max(losses)},
        "weights_changed": True, "initial_weight_hash": manifest["initial_weight_hash"],
        "final_weight_hash": final["weight_hash"], "exploration_rate": final["exploration_rate"],
        "training_elapsed_s": duration, "steps_per_second": final["step"] / duration,
        "validation_elapsed_s": sum(state["validation_elapsed_s"] for state in states),
        "trainer_peak_rss_mib": max(state["trainer_peak_rss_mib"] for state in states),
        "checkpoint_loads": final["checkpoint_loads"],
        "fairness_interventions": sum(row["fairness_intervention"] is not None for row in tables["steps"]),
        "emergency_override_decisions": sum(row["emergency_override_at_decision"] for row in tables["steps"]),
        "changed_actions": sum(row["requested_action"] != row["applied_action"] for row in tables["steps"]),
        "training_episode_metric_means": training_metrics,
        "selection_key": selection_key, "best": best, "last": last, "best_validation": validation,
    }
    write_json(run / "summary.json", summary)
    write_table(run, "run_metrics", [{key: value for key, value in summary.items() if key != "best_validation"}])
    (run / "experiment_notes.md").write_text(
        f"# {manifest['controller_id']} {manifest['purpose']}\n\n"
        f"- CPU device, training seed {manifest['config']['training_seed']}, {final['step']} transitions.\n"
        f"- Completed episodes {summary['completed_episodes']}, scenario steps {summary['scenario_steps']}.\n"
        f"- Training traffic seeds {summary['traffic_seeds']}.\n"
        f"- Training {duration:.2f} s, {summary['steps_per_second']:.2f} steps/s, peak trainer RSS "
        f"{summary['trainer_peak_rss_mib']:.1f} MiB.\n"
        f"- Final optimizer updates {final['updates']}, replay size {final['replay_size']}, "
        f"last loss {losses[-1]:.6g}, epsilon {final['exploration_rate']:.3f}.\n"
        f"- Best checkpoint {best['step']}, validation mean {selection_key} {best['validation_score']:.3f} s.\n"
        "- Model files are local research artifacts. See run.json for settings and versions, "
        "validation.csv for fixed validation cases, and steps.csv for proposed and applied actions.\n",
        encoding="utf-8",
    )
    return summary


def peak_rss_mib() -> float:
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss / (1024**2 if sys.platform == "darwin" else 1024)


def train(run: Path, controller_id: str, config: TrainingConfig, *, purpose: str = "pilot",
          resume: bool = False, stop_after: int | None = None) -> dict:
    """Run with atomic, post-update checkpoints; resume only trusted local runs."""
    import fcntl

    if controller_id not in MODEL_PROFILES:
        raise ValueError(f"unknown model: {controller_id}")
    stop = config.total_steps if stop_after is None else stop_after
    if not 0 < stop <= config.total_steps or stop % config.train_freq:
        raise ValueError("stop_after must be within the training budget and align with train_freq")
    run.mkdir(parents=True, exist_ok=True)
    with (run / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return _train_locked(run, controller_id, config, purpose, resume, stop)


def _train_locked(run, controller_id, config, purpose, resume, stop) -> dict:
    metadata_path = run / "run.json"
    if resume != metadata_path.is_file():
        raise ValueError("use --resume for an existing run and a new run name otherwise")
    identity = json.loads(json.dumps({
        "controller_id": controller_id, "config": asdict(config), "purpose": purpose,
        "observation_profile": config.profile(controller_id),
        "reward": asdict(objective(controller_id, config)), "fairness": asdict(fairness_config(controller_id, config)),
        "versions": {name: version(name) for name in ("stable-baselines3", "gymnasium", "torch", "numpy", "eclipse-sumo", "traci")},
    }))
    previous_manifest = read_json(metadata_path) if resume else None
    if previous_manifest is not None:
        defaults = json.loads(json.dumps(asdict(TrainingConfig())))
        previous_manifest["config"] = defaults | previous_manifest["config"]
        if "observation_profile" not in previous_manifest:
            previous_manifest["observation_profile"] = MODEL_PROFILES[controller_id]
            previous_manifest["reward"]["observation_profile"] = MODEL_PROFILES[controller_id]
            if controller_id == "human_centric_dqn":
                previous_manifest["reward"]["vehicle_weight"] = 0.0
        if any(previous_manifest[key] != value for key, value in identity.items()):
            raise ValueError("resume requires the original model, configuration and software versions")
    root = run / "checkpoints"
    root.mkdir(exist_ok=True)
    paths = sorted(path for path in root.glob("step-*") if path.is_dir())
    torch.set_num_threads(config.cpu_threads)
    torch.use_deterministic_algorithms(True)
    scenario_env = ScenarioMixEnv(controller_id, config, run / "routes")
    vec = DummyVecEnv([lambda: scenario_env])
    try:
        if paths:
            model, state = restore(paths[-1], scenario_env, vec)
            totals = state["totals"]
            loads = state["checkpoint_loads"] + 1
        else:
            model = create_model(config, vec)
            totals = dict(completed_episodes=0, completed_episode_rewards=0.0,
                          episode_reward=0.0, episode_interventions=0)
            loads = 0
        if not resume:
            selection_key = "mean_demand_delay_vehicle_s" if controller_id == "standard_dqn" else "mean_demand_delay_person_s"
            manifest = {
                **identity, "device": "cpu", "policy": "MlpPolicy", "selection_key": selection_key,
                "environment": collect(), "initial_weight_hash": weight_hash(model),
            }
            write_json(metadata_path, manifest)
        else:
            manifest = previous_manifest
        if model.num_timesteps > stop:
            raise ValueError("stop_after is earlier than the latest saved checkpoint")
        model.set_logger(configure(str(run), format_strings=[]))
        while model.num_timesteps < stop:
            start_step = model.num_timesteps
            target_step = min(stop, (start_step // config.checkpoint_interval + 1) * config.checkpoint_interval)
            trace = TrainingTrace(totals, start_step)
            started = time.perf_counter()
            model.learn(target_step - start_step, reset_num_timesteps=False, callback=trace, log_interval=None)
            training_elapsed = time.perf_counter() - started
            if model.num_timesteps != target_step:
                raise RuntimeError("DQN did not stop on the requested rollout boundary")
            started = time.perf_counter()
            validation = validate(model, controller_id, config, run / "routes")
            validation_elapsed = time.perf_counter() - started
            score = mean_metric(validation, "demand", manifest["selection_key"])
            if score is None:
                raise RuntimeError("validation demand delay could not be measured")
            state = {
                "step": target_step, "training_elapsed_s": training_elapsed, "validation_elapsed_s": validation_elapsed,
                "episode_index": scenario_env.episode_index, "episode_actions": scenario_env.actions,
                "totals": totals, "replay_size": model.replay_buffer.size(), "updates": model._n_updates,
                "weight_hash": weight_hash(model), "validation_score": score,
                "exploration_rate": model.exploration_rate, "trainer_peak_rss_mib": peak_rss_mib(),
                "checkpoint_loads": loads,
            }
            paths.append(checkpoint(root, model, state, trace, validation))
            print(f"{controller_id} step={target_step} replay={state['replay_size']} updates={state['updates']} "
                  f"epsilon={model.exploration_rate:.3f} validation={score:.3f}", flush=True)
    finally:
        vec.close()
    if stop < config.total_steps:
        return state
    return finish(run, paths, manifest)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODEL_PROFILES, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--run-name", required=True)
    parser.add_argument("--steps", type=int)
    parser.add_argument("--training-seed", type=int)
    parser.add_argument("--cpu-threads", type=int)
    parser.add_argument("--stop-after", type=int)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--purpose", choices=("pilot", "training_runs"), default="pilot")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]+", args.run_name):
        parser.error("--run-name may contain only letters, digits, underscores and hyphens")
    try:
        config = TrainingConfig.load(args.config)
        config = replace(config, **{
            key: value for key, value in {"total_steps": args.steps, "training_seed": args.training_seed,
                                          "cpu_threads": args.cpu_threads}.items() if value is not None
        })
        root = MODELS_ROOT / args.model / args.purpose / args.run_name
        if MODELS_ROOT.resolve() not in root.resolve().parents:
            raise ValueError("run directory must stay inside models/")
        train(root, args.model, config, purpose=args.purpose, resume=args.resume, stop_after=args.stop_after)
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
