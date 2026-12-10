"""Validated, reproducible settings for CPU DQN runs."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, fields
from pathlib import Path

from simulation.scenarios import get_scenario, scenario_ids

MODEL_PROFILES = {"standard_dqn": "standard_v1", "human_centric_dqn": "human_centric_v1"}


@dataclass(frozen=True)
class TrainingConfig:
    total_steps: int = 5000
    training_seed: int = 7
    traffic_seed_start: int = 1000
    validation_seed_start: int = 500
    scenarios: tuple[str, ...] = scenario_ids()
    cpu_threads: int = 1
    checkpoint_interval: int = 1000
    duration_s: int = 300
    decision_interval_s: int = 5
    ambulance_priority: bool = True
    net_arch: tuple[int, ...] = (64, 64)
    learning_rate: float = 0.0003
    buffer_size: int = 50000
    batch_size: int = 64
    gamma: float = 0.99
    learning_starts: int = 1000
    train_freq: int = 4
    gradient_steps: int = 1
    target_update_interval: int = 1000
    exploration_initial_eps: float = 1.0
    exploration_final_eps: float = 0.05
    exploration_fraction: float = 0.3
    standard_scale: float = 100.0
    human_scale: float = 500.0
    fairness_weight: float = 1.0
    waiting_threshold_s: float = 90.0
    max_unserved_s: float = 90.0
    human_fairness_enabled: bool = True
    observation_version: int = 1
    human_reward: str = "person"
    vehicle_weight: float = 0.0
    validation_repeats: int = 1
    validation_stress: bool = False
    fast_start: bool = False

    def __post_init__(self) -> None:
        for entry in fields(self):
            value = getattr(self, entry.name)
            default = getattr(type(self), entry.name)
            if isinstance(default, bool):
                if type(value) is not bool:
                    raise ValueError(f"{entry.name} must be a boolean")
            elif isinstance(default, int):
                minimum = 0 if entry.name in {"training_seed", "learning_starts"} else 1
                if type(value) is not int or value < minimum:
                    raise ValueError(f"{entry.name} must be an integer >= {minimum}")
            elif isinstance(default, float):
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise ValueError(f"{entry.name} must be a finite number")

        if not 1000 <= self.traffic_seed_start <= 1999:
            raise ValueError("traffic_seed_start must be in 1000–1999")
        if not 500 <= self.validation_seed_start <= 599:
            raise ValueError("validation_seed_start must be in 500–599")
        if not self.scenarios or len(set(self.scenarios)) != len(self.scenarios):
            raise ValueError("scenarios must be nonempty with no duplicates")
        for name in self.scenarios:
            get_scenario(name).with_overrides(duration_s=self.duration_s)
        if self.decision_interval_s > self.duration_s:
            raise ValueError("decision_interval_s must not exceed duration_s")
        if not self.net_arch or any(type(width) is not int or width <= 0 for width in self.net_arch):
            raise ValueError("net_arch must contain positive integer widths")
        if not 0 <= self.training_seed < 2**32:
            raise ValueError("training_seed must fit in an unsigned 32-bit integer")
        if self.total_steps <= self.learning_starts or self.batch_size > self.buffer_size:
            raise ValueError("total_steps must exceed learning_starts and batch_size must fit in the buffer")
        if self.total_steps % self.train_freq or self.checkpoint_interval % self.train_freq:
            raise ValueError("total_steps and checkpoint_interval must be multiples of train_freq")
        if not (0 < self.exploration_fraction <= 1 and 0 <= self.exploration_final_eps
                <= self.exploration_initial_eps <= 1 and 0 <= self.gamma <= 1):
            raise ValueError("invalid gamma or exploration settings")
        for name in ("learning_rate", "standard_scale", "human_scale", "waiting_threshold_s", "max_unserved_s"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if self.fairness_weight < 0 or self.vehicle_weight < 0:
            raise ValueError("reward weights must be non-negative")
        if self.observation_version not in (1, 2) or self.human_reward not in ("person", "vehicle"):
            raise ValueError("unknown observation_version or human_reward")
        if self.validation_repeats * len(self.scenarios) > 100:
            raise ValueError("validation cases must fit in the 100 distinct reserved seeds")
        if self.validation_stress and self.validation_repeats != 3:
            raise ValueError("the stress protocol requires exactly three validation repeats")

    def profile(self, controller_id: str) -> str:
        return MODEL_PROFILES[controller_id][:-1] + str(self.observation_version)

    def episode_case(self, index: int) -> tuple[str, int]:
        cycle, offset = divmod(index, 1000)
        return self.scenarios[index % len(self.scenarios)], 1000 + (self.traffic_seed_start - 1000 + offset + cycle) % 1000

    def validation_cases(self) -> tuple[tuple[str, int], ...]:
        return tuple((name, 500 + (self.validation_seed_start - 500 + i) % 100)
                     for i, name in enumerate(self.scenarios * self.validation_repeats))

    @classmethod
    def load(cls, path: Path) -> TrainingConfig:
        values = json.loads(path.read_text())
        if not isinstance(values, dict):
            raise ValueError("training configuration must be a JSON object")
        for key in ("scenarios", "net_arch"):
            if key in values:
                if not isinstance(values[key], list):
                    raise ValueError(f"{key} must be an array")
                values[key] = tuple(values[key])
        return cls(**values)
