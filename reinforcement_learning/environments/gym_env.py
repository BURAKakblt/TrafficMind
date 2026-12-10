"""Gymnasium adapter for TrafficMind's headless signal simulation."""

from __future__ import annotations

import math
from collections.abc import Callable
from numbers import Integral
from typing import Any

import gymnasium as gym
import numpy as np
from numpy.typing import NDArray

from reinforcement_learning.rewards import RewardBreakdown
from simulation.environment import (
    EnvConfig,
    InvalidActionPolicy,
    RewardSignals,
    TrafficSignalEnv,
)
from simulation.metrics.report import MetricsReport

RewardFunction = Callable[[RewardSignals], float | RewardBreakdown]


class TrafficMindGymEnv(gym.Env[NDArray[np.float32], int]):
    """Expose the existing observation, action and metric contracts to Gymnasium."""

    metadata = {"render_modes": []}
    render_mode = None

    def __init__(
        self,
        config: EnvConfig | None = None,
        *,
        reward_fn: RewardFunction,
        render_mode: str | None = None,
    ) -> None:
        super().__init__()
        if render_mode is not None:
            raise ValueError("TrafficMindGymEnv is headless; render_mode must be None")
        if not callable(reward_fn):
            raise TypeError("reward_fn must be callable")
        self._environment = TrafficSignalEnv(config)
        reward_profile = getattr(reward_fn, "observation_profile", None)
        if reward_profile is not None and reward_profile != self._environment.schema.profile:
            raise ValueError(f"reward_fn requires observation profile {reward_profile!r}")
        self._reward_fn = reward_fn
        self.observation_space = gym.spaces.Box(
            low=0.0, high=1.0, shape=(self._environment.schema.size,), dtype=np.float32
        )
        self.action_space = gym.spaces.Discrete(self._environment.action_space.n)

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict[str, Any] | None = None,
    ) -> tuple[NDArray[np.float32], dict[str, Any]]:
        """Reset Gymnasium's RNG and set traffic independently via options."""

        try:
            super().reset(seed=seed)
            options = options or {}
            traffic_seed = options.get("traffic_seed", seed)
            if traffic_seed is not None:
                if not isinstance(traffic_seed, Integral) or isinstance(traffic_seed, bool) or traffic_seed < 0:
                    raise ValueError("traffic_seed must be a non-negative integer or None")
                traffic_seed = int(traffic_seed)
            observation, info = self._environment.reset(seed=traffic_seed)
            return np.asarray(observation.normalized, dtype=np.float32), info
        except BaseException:
            self.close()
            raise

    def step(
        self, action: int
    ) -> tuple[NDArray[np.float32], float, bool, bool, dict[str, Any]]:
        # Parse before advancing SUMO. Rejected inputs leave the episode retryable.
        if isinstance(action, Integral) and not isinstance(action, bool):
            action = int(action)
        parsed, _ = self._environment.action_space.parse(action, InvalidActionPolicy.RAISE)
        try:
            result = self._environment.step(int(parsed))
            reward_result = self._reward_fn(result.signals)
            breakdown = reward_result if isinstance(reward_result, RewardBreakdown) else None
            reward = float(breakdown.reward if breakdown is not None else reward_result)
            if not math.isfinite(reward):
                raise ValueError(f"reward_fn must return a finite reward; got {reward!r}")
            info = result.info.to_dict()
            info["decision_time_s"] = result.info.time_s - result.signals.interval_s
            info["reward_signals"] = result.signals.to_dict()
            if breakdown is not None:
                info["reward_components"] = breakdown.to_dict()
            if result.terminated or result.truncated:
                info["metrics"] = self.get_metrics().to_dict()
            observation = np.asarray(result.observation.normalized, dtype=np.float32)
            return observation, reward, result.terminated, result.truncated, info
        except BaseException:
            self.close()
            raise

    def get_metrics(self) -> MetricsReport:
        """Read the current or final B07 report while the episode is open."""

        return self._environment.get_metrics()

    def render(self) -> None:
        """Headless mode produces no frames."""

        return None

    def close(self) -> None:
        self._environment.close()
