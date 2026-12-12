"""Staged V2 CPU training with separate traffic panels and resumable checkpoints."""

from __future__ import annotations

import argparse
import json
import pickle
import resource
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory

import gymnasium as gym
import numpy as np
import torch
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.logger import configure
from stable_baselines3.common.vec_env import DummyVecEnv

from experiments.v2_study import WORK, matrix, run_matrix, study_deadline
from reinforcement_learning.agents.v2_algorithms import DoubleDQN, DuelingPolicy, PrioritizedDQN, PriorityReplay
from reinforcement_learning.environments.gym_env import TrafficMindGymEnv
from reinforcement_learning.rewards.v2 import V2Reward
from reinforcement_learning.training.train import BudgetDQN, restore_rng, rng_state, sha256
from simulation.config import PassengerAssumptions
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.learned import ModelCard
from simulation.environment import ACTION_SPACE_ID, EnvConfig, FairnessConfig, get_schema
from experiments.final_evaluation import SCENARIOS

STEPS = 10080


@dataclass(frozen=True)
class Recipe:
    name: str
    algorithm: str = "dqn"
    reward: str = "mixed"
    profile: str = "trafficmind_v3"
    scheduling: str = "mixed"
    randomize: bool = False
    seed: int = 7
    steps: int = STEPS
    learning_rate: float = .0003
    gamma: float = .97
    architecture: tuple[int, ...] = (64, 64)
    interval: int = 5

    @property
    def identity(self):
        return f"v2_learned_{self.name}_s{self.seed}_t{self.steps}"


RECIPES = {
    recipe.name: recipe for recipe in (
        Recipe("person_v1", reward="person", profile="human_centric_v1"),
        Recipe("mixed_v1", profile="human_centric_v1"),
        Recipe("mixed_v3"),
        Recipe("double", algorithm="double"),
        Recipe("dueling", algorithm="dueling"),
        Recipe("double_dueling", algorithm="double_dueling"),
        Recipe("ppo", algorithm="ppo"),
        Recipe("dynamic", reward="dynamic"),
        Recipe("tail", reward="tail"),
        Recipe("constrained", reward="constrained"),
        Recipe("curriculum", scheduling="curriculum", randomize=True),
        Recipe("randomized", randomize=True),
        Recipe("per", algorithm="per"),
        Recipe("pressure_warm", scheduling="warm"),
        Recipe("compact", architecture=(32, 32), learning_rate=.0005, gamma=.95),
    )
}


def training_case(index: int, recipe: Recipe):
    seed = 2000 + (index * 41 + index // 5) % 2000
    scenario = SCENARIOS[index % len(SCENARIOS)]
    if recipe.scheduling == "curriculum":
        progress = index * (300 / recipe.interval) / recipe.steps
        available = 2 if progress < .15 else 3 if progress < .3 else len(SCENARIOS)
        scenario = SCENARIOS[index % available]
    overrides = {}
    if recipe.randomize:
        rng = np.random.default_rng(seed)
        overrides = {"density": round(float(rng.uniform(.8, 1.2)), 3),
                     "passengers": PassengerAssumptions(car=int(rng.integers(1, 3)), bus=int(rng.integers(25, 56)))}
    return scenario, seed, overrides


class StudyEnv(gym.Env):
    def __init__(self, recipe: Recipe):
        super().__init__()
        self.recipe = recipe
        self.episode_index = -1
        self.current = None
        self.actions = []
        schema = get_schema(recipe.profile)
        self.observation_space = gym.spaces.Box(0, 1, (schema.size,), dtype=np.float32)
        self.action_space = gym.spaces.Discrete(3)

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        if seed is not None:
            self.action_space.seed(seed)
        self.close()
        self.episode_index += 1
        self.actions = []
        scenario, traffic, overrides = training_case(self.episode_index, self.recipe)
        self.current = TrafficMindGymEnv(EnvConfig(
            scenario_id=scenario, observation_profile=self.recipe.profile, duration_s=300,
            decision_interval_s=self.recipe.interval, connect_retry_interval_s=.025,
            scenario_overrides=overrides, output_dir=WORK / "training_routes",
            ambulance_priority=EmergencyPriorityConfig(enabled=scenario == "ambulance_emergency"),
            fairness=FairnessConfig(enabled=True),
        ), reward_fn=V2Reward(self.recipe.reward, self.recipe.profile))
        return self.current.reset(options={"traffic_seed": traffic})

    def step(self, action):
        result = self.current.step(action)
        self.actions.append(int(action))
        return result

    def close(self):
        if self.current is not None:
            self.current.close()
            self.current = None


class Trace(BaseCallback):
    def __init__(self, rows, since, deadline):
        super().__init__()
        self.rows, self.since, self.deadline = rows, since, deadline
        self.samples = []
        self.requested = [0, 0, 0]
        self.applied = [0, 0, 0]

    def _on_step(self) -> bool:
        info = self.locals["infos"][0]
        self.requested[info["requested_action"]] += 1
        self.applied[info["applied_action"]] += 1
        self.samples.append(info["reward_components"])
        if self.locals["dones"][0]:
            self.rows.append({
                "step": self.num_timesteps, "since_start_s": time.perf_counter() - self.since,
                "requested": self.requested, "applied": self.applied,
                "reward": {k: mean(row[k] for row in self.samples) for k in
                           ("reward", "network_waiting_cost", "blocked_waiting_cost", "fairness_penalty", "vehicle_regularization")},
                "metrics": info["metrics"],
            })
            self.samples, self.requested, self.applied = [], [0, 0, 0], [0, 0, 0]
        return self.deadline is None or time.time() < self.deadline


def model_class(recipe):
    return {
        "ppo": PPO, "dqn": BudgetDQN, "double": DoubleDQN, "dueling": BudgetDQN, "double_dueling": DoubleDQN,
        "per": PrioritizedDQN,
    }[recipe.algorithm]


def fit(recipe: Recipe, vec):
    model = model_class(recipe)
    common = dict(learning_rate=recipe.learning_rate, gamma=recipe.gamma, seed=recipe.seed,
                  batch_size=64 if model is not PPO else 60, device="cpu",
                  policy_kwargs={"net_arch": list(recipe.architecture)})
    if model is PPO:
        return model("MlpPolicy", vec, n_steps=240, n_epochs=4, gae_lambda=.95, clip_range=.2, **common)
    policy = DuelingPolicy if "dueling" in recipe.algorithm else "MlpPolicy"
    trained = model(policy, vec, buffer_size=50000, learning_starts=1000, train_freq=4,
                    gradient_steps=1, target_update_interval=2000, exploration_fraction=.5,
                    exploration_initial_eps=.25 if recipe.scheduling == "warm" else 1.0,
                    exploration_final_eps=.10, replay_buffer_class=PriorityReplay if recipe.algorithm == "per" else None,
                    **common)
    trained.training_budget = recipe.steps
    return trained


def warm_start(model, recipe):
    """Distill a causal approach-pressure teacher on separate training episodes."""
    from experiments.v2_study import PRESSURES
    from simulation.controllers.base import StepContext
    from simulation.controllers.research_v2 import ApproachPressure
    from simulation.environment.actions import ActionSpace

    teacher = ApproachPressure(PRESSURES["v2_pressure_person_flow"])
    env = StudyEnv(recipe)
    env.episode_index = 1199
    examples, labels = [], []
    try:
        for _ in range(40):
            observation, _ = env.reset()
            teacher.reset()
            core = env.current._environment
            while True:
                snapshot = core._snapshot
                teacher.on_step(StepContext(snapshot, core._collector, core._timings))
                decision = teacher.decide(snapshot.intersection, snapshot.time_s)
                action = int(ActionSpace.action_for_phase(decision.phase))
                examples.append(observation)
                labels.append(action)
                observation, _, terminated, truncated, _ = env.step(action)
                if terminated or truncated:
                    break
        x = torch.as_tensor(np.asarray(examples))
        y = torch.as_tensor(labels)
        optimizer = model.policy.optimizer
        for _ in range(20):
            for indices in torch.randperm(len(y)).split(64):
                loss = torch.nn.functional.cross_entropy(model.q_net(x[indices]), y[indices])
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
        model.q_net_target.load_state_dict(model.q_net.state_dict())
        with torch.inference_mode():
            accuracy = (model.q_net(x).argmax(dim=1) == y).float().mean().item()
        return {"demonstrations": len(labels), "training_accuracy": accuracy}
    finally:
        env.close()


def save_checkpoint(root, model, env, rows):
    with TemporaryDirectory(prefix=".writing-", dir=root) as scratch:
        stage = Path(scratch)
        model.save(stage / "model.zip")
        if isinstance(model, BudgetDQN):
            model.save_replay_buffer(stage / "replay.pkl")
        with (stage / "state.pkl").open("wb") as stream:
            pickle.dump((env.episode_index, env.actions, rng_state(model), rows), stream)
        hashes = {p.name: sha256(p) for p in stage.iterdir()}
        (stage / "hashes.json").write_text(json.dumps(hashes, sort_keys=True))
        stage.rename(root / f"step-{model.num_timesteps:07d}")


def resume(checkpoint, vec, env, recipe):
    checksums = json.loads((checkpoint / "hashes.json").read_text())
    if any(sha256(checkpoint / name) != expected for name, expected in checksums.items()):
        raise ValueError("V2 checkpoint checksum mismatch")
    model = model_class(recipe).load(checkpoint / "model.zip", device="cpu", env=vec, force_reset=False)
    if isinstance(model, BudgetDQN):
        model.load_replay_buffer(checkpoint / "replay.pkl")
    with (checkpoint / "state.pkl").open("rb") as stream:
        index, actions, rng, rows = pickle.load(stream)
    env.episode_index = index - 1
    observation = vec.reset()[0]
    for action in actions:
        observation, _, done, truncated, _ = env.step(action)
        if done or truncated:
            raise RuntimeError("V2 restored episode ended early")
    np.testing.assert_array_equal(observation, model._last_obs[0])
    restore_rng(rng, model)
    return model, rows


def train_one(recipe: Recipe, deadline=None):
    folder = WORK / "models" / recipe.identity
    folder.mkdir(parents=True, exist_ok=True)
    config = json.dumps(asdict(recipe), sort_keys=True)
    path = folder / "recipe.json"
    if path.exists() and path.read_text() != config:
        raise ValueError("V2 recipe changed for an existing identifier")
    path.write_text(config)
    if (folder / "model_card.json").exists():
        return recipe.identity
    torch.set_num_threads(1)
    started = time.perf_counter()
    env = StudyEnv(recipe)
    vec = DummyVecEnv([lambda: env])
    try:
        stages = sorted(folder.glob("step-*"))
        model, rows = resume(stages[-1], vec, env, recipe) if stages else (fit(recipe, vec), [])
        if not stages and recipe.scheduling == "warm":
            (folder / "demonstrations.json").write_text(json.dumps(warm_start(model, recipe)))
        model.set_logger(configure(str(folder), ["csv"]))
        trace = Trace(rows, started, deadline)
        # PPO uses 240-step rollouts. A boundary at a whole rollout makes checkpoint resumes comparable.
        cadence = 5040
        while model.num_timesteps < recipe.steps:
            goal = min(((model.num_timesteps // cadence) + 1) * cadence, recipe.steps)
            first = model.num_timesteps == 0
            model.learn(goal - model.num_timesteps, reset_num_timesteps=first, callback=trace)
            if model.num_timesteps != goal:
                raise TimeoutError(f"V2 time budget reached at {recipe.identity}; last checkpoint retained")
            save_checkpoint(folder, model, env, rows)
        model.save(folder / "model.zip")
        digest = sha256(folder / "model.zip")
        (folder / "training.json").write_text(json.dumps({"episodes": rows, "elapsed_s": time.perf_counter() - started,
                    "peak_rss_native": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss, "recipe": asdict(recipe)}))
        schema = get_schema(recipe.profile)
        card = ModelCard(recipe.identity, recipe.algorithm, recipe.profile, schema.schema_id, ACTION_SPACE_ID,
                         "model.zip", "stable-baselines3", recipe.interval, training={
                            "version": "trafficmind-v2-research-r1", "model_sha256": digest, "training_seed": recipe.seed,
                            "fairness": {"enabled": True, "max_unserved_s": 90}, "device": "cpu", "steps": recipe.steps,
                            "hyperparameters": {"net_arch": list(recipe.architecture), **asdict(recipe)},
                            "reward": {"mode": recipe.reward, "people_scale": 500},
                         })
        card.save(folder)
        return recipe.identity
    finally:
        vec.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["pilots", "train", "long"])
    parser.add_argument("--recipes", nargs="+", choices=RECIPES)
    parser.add_argument("--seed", nargs="+", type=int, default=[7])
    parser.add_argument("--steps", type=int, default=STEPS)
    args = parser.parse_args()
    deadline = study_deadline()
    names = args.recipes or list(RECIPES)
    for name in names:
        for seed in args.seed:
            recipe = replace(RECIPES[name], seed=seed, steps=args.steps)
            if time.time() >= deadline:
                raise TimeoutError("V2 time budget reached")
            candidate = train_one(recipe, deadline)
            print(candidate, "trained", flush=True)
            seeds = range(4010, 4013) if args.stage != "long" else range(4010, 4016)
            run_matrix(f"{candidate}-development", matrix((candidate,), seeds, variants=True), deadline=deadline)


if __name__ == "__main__":
    main()
