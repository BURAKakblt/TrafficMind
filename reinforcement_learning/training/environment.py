"""Shared SUMO episode setup and deterministic traffic scheduling."""

from __future__ import annotations

from pathlib import Path

import gymnasium as gym

from reinforcement_learning.environments.gym_env import TrafficMindGymEnv
from reinforcement_learning.rewards import HumanCentricReward, StandardReward
from reinforcement_learning.training.config import TrainingConfig
from simulation.config import PassengerAssumptions
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.environment import EnvConfig, FairnessConfig


def objective(controller_id: str, config: TrainingConfig):
    profile = config.profile(controller_id)
    if controller_id == "standard_dqn" or config.human_reward == "vehicle":
        return StandardReward(scale=config.standard_scale, observation_profile=profile)
    return HumanCentricReward(scale=config.human_scale, fairness_weight=config.fairness_weight,
                             observation_profile=profile, vehicle_weight=config.vehicle_weight)


def fairness_config(controller_id: str, config: TrainingConfig) -> FairnessConfig:
    return FairnessConfig(
        enabled=controller_id == "human_centric_dqn" and config.human_fairness_enabled,
        max_unserved_s=config.max_unserved_s,
    )


def validation_overrides(config: TrainingConfig, scenario: str, seed: int) -> dict:
    if not config.validation_stress:
        return {}
    repeat = ((seed - config.validation_seed_start) % 100) // len(config.scenarios)
    if repeat == 0:
        return {}
    density = 1.20 if repeat == 1 else 0.85
    overrides = {"density": density}
    if scenario == "public_transport_heavy":
        overrides["passengers"] = PassengerAssumptions(bus=60 if repeat == 1 else 25)
    return overrides


def make_episode(
    controller_id: str, config: TrainingConfig, scenario: str, routes: Path, *, overrides: dict | None = None,
) -> TrafficMindGymEnv:
    return TrafficMindGymEnv(
        EnvConfig(
            scenario_id=scenario,
            observation_profile=config.profile(controller_id),
            duration_s=config.duration_s,
            decision_interval_s=config.decision_interval_s,
            ambulance_priority=EmergencyPriorityConfig(enabled=config.ambulance_priority),
            waiting_threshold_s=config.waiting_threshold_s,
            fairness=fairness_config(controller_id, config),
            output_dir=routes,
            scenario_overrides=overrides or {},
            connect_retry_interval_s=0.025 if config.fast_start else None,
        ),
        reward_fn=objective(controller_id, config),
    )


class ScenarioMixEnv(gym.Env):
    """Select the next scenario/traffic seed on each VecEnv reset."""

    def __init__(self, controller_id: str, config: TrainingConfig, routes: Path) -> None:
        super().__init__()
        self.controller_id = controller_id
        self.config = config
        self.routes = routes
        self.episode_index = -1
        self.actions: list[int] = []
        self.current = make_episode(controller_id, config, config.scenarios[0], routes)
        self.observation_space = self.current.observation_space
        self.action_space = self.current.action_space

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        self.close()
        self.episode_index += 1
        self.actions = []
        scenario, traffic_seed = self.config.episode_case(self.episode_index)
        self.current = make_episode(self.controller_id, self.config, scenario, self.routes)
        observation, self.episode_info = self.current.reset(options={"traffic_seed": traffic_seed})
        return observation, self.episode_info

    def step(self, action):
        observation, reward, terminated, truncated, info = self.current.step(action)
        self.actions.append(int(action))
        info.update(episode_index=self.episode_index + 1, **self.episode_info)
        return observation, reward, terminated, truncated, info

    def close(self) -> None:
        self.current.close()
