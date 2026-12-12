"""Training traces and fixed, greedy validation episodes."""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from statistics import fmean

from stable_baselines3.common.callbacks import BaseCallback

from reinforcement_learning.training.environment import make_episode, validation_overrides
from simulation.metrics.report import flatten


def write_json(path: Path, value) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_table(directory: Path, name: str, rows: list[dict]) -> None:
    write_json(directory / f"{name}.json", rows)
    flat = [flatten(row) for row in rows]
    columns = list(dict.fromkeys(key for row in flat for key in row))
    with (directory / f"{name}.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(flat)


def signals_record(info: dict) -> dict:
    return {
        "time_s": info["decision_time_s"],
        "requested_action": info["requested_action"],
        "applied_action": info["applied_action"],
        "requested_phase": info["requested_phase"],
        "request_status": info["request_status"],
        "emergency_override": info["emergency_override"],
        "emergency_override_at_decision": info["emergency_override_at_decision"],
        "fairness_intervention": info["fairness_intervention"],
        "cost": info["reward_components"],
    }


class TrainingTrace(BaseCallback):
    def __init__(self, totals: dict, initial_step: int) -> None:
        super().__init__()
        self.totals = totals
        self.last_learning_step = initial_step
        self.steps: list[dict] = []
        self.episodes: list[dict] = []
        self.learning: list[dict] = []

    def _on_step(self) -> bool:
        info = self.locals["infos"][0]
        reward = float(self.locals["rewards"][0])
        proposed = int(self.locals["buffer_actions"][0])
        if not math.isfinite(reward) or proposed != info["requested_action"]:
            raise RuntimeError("invalid DQN replay reward or action")
        row = signals_record(info)
        self.steps.append({
            "step": self.num_timesteps,
            "episode": info["episode_index"],
            "scenario": info["scenario_id"],
            "traffic_seed": info["traffic_seed"],
            "demand_fingerprint": info["demand_fingerprint"],
            "replay_action": proposed,
            "replay_reward": reward,
            "schedule_epsilon": self.model.exploration_rate,
            "effective_epsilon": 1.0 if self.num_timesteps <= self.model.learning_starts
            else self.model.exploration_rate,
            **row,
        })
        self.totals["episode_reward"] += info["reward_components"]["reward"]
        self.totals["episode_interventions"] += int(info["fairness_intervention"] is not None)
        if self.locals["dones"][0]:
            self.totals["completed_episodes"] += 1
            self.totals["completed_episode_rewards"] += self.totals["episode_reward"]
            self.episodes.append({
                "step": self.num_timesteps, "episode": info["episode_index"],
                "scenario": info["scenario_id"], "traffic_seed": info["traffic_seed"],
                "demand_fingerprint": info["demand_fingerprint"],
                "reward": self.totals["episode_reward"],
                "mean_episode_reward": (
                    self.totals["completed_episode_rewards"] / self.totals["completed_episodes"]
                ),
                "fairness_interventions": self.totals["episode_interventions"],
                "metrics": info["metrics"],
            })
            self.totals.update(episode_reward=0.0, episode_interventions=0)
        return True

    def _record_learning(self) -> None:
        if self.num_timesteps <= self.last_learning_step:
            return
        loss = self.logger.name_to_value.get("train/loss")
        if loss is not None and not math.isfinite(loss):
            raise RuntimeError("DQN loss became non-finite")
        self.learning.append({
            "step": self.num_timesteps, "loss": loss,
            "exploration_rate": self.model.exploration_rate,
            "updates": self.model._n_updates,
            "replay_size": self.model.replay_buffer.size(),
        })
        self.last_learning_step = self.num_timesteps

    def _on_rollout_start(self) -> None:
        self._record_learning()

    def _on_training_end(self) -> None:
        self._record_learning()


def validate(model, controller_id, config, routes: Path) -> list[dict]:
    reports = []
    for scenario, traffic_seed in config.validation_cases():
        overrides = validation_overrides(config, scenario, traffic_seed)
        with make_episode(controller_id, config, scenario, routes, overrides=overrides) as env:
            observation, info = env.reset(options={"traffic_seed": traffic_seed})
            reward_total = 0.0
            interventions = 0
            switches = 0
            requested_actions = [0, 0, 0]
            applied_actions = [0, 0, 0]
            while True:
                action, _ = model.predict(observation, deterministic=True)
                action = action.item()
                if not env.action_space.contains(action):
                    raise RuntimeError(f"invalid greedy action: {action}")
                observation, reward, terminated, truncated, result = env.step(action)
                reward_total += reward
                interventions += int(result["fairness_intervention"] is not None)
                switches += result["reward_signals"]["green_switches"]
                requested_actions[action] += 1
                applied_actions[result["applied_action"]] += 1
                if terminated or truncated:
                    break
            reports.append({
                "scenario": scenario, "traffic_seed": traffic_seed,
                "demand_fingerprint": info["demand_fingerprint"],
                "reward": reward_total, "fairness_interventions": interventions, "metrics": result["metrics"],
                "green_switches": switches, "requested_actions": requested_actions, "applied_actions": applied_actions,
            })
    return reports


def mean_metric(rows: list[dict], group: str, key: str) -> float | None:
    values = [row["metrics"][group][key] for row in rows if row["metrics"][group][key] is not None]
    return fmean(values) if values else None
