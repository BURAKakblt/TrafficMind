from dataclasses import replace
import json
from pathlib import Path

import numpy as np
import pytest

from reinforcement_learning.training.config import MODEL_PROFILES, TrainingConfig
from simulation.controllers.learned import ModelCard


def small_config(**kwargs):
    base = TrainingConfig(
        scenarios=("balanced_traffic", "unbalanced_traffic"), duration_s=24, decision_interval_s=2,
        total_steps=32, checkpoint_interval=8, learning_starts=4, train_freq=4,
        buffer_size=64, batch_size=4, target_update_interval=8,
    )
    return replace(base, **kwargs)


def test_pilot_config_and_traffic_seed_separation():
    path = Path(__file__).resolve().parents[1] / "reinforcement_learning/training/pilot.json"
    config = TrainingConfig.load(path)
    assert config.total_steps == 5000 and config.net_arch == (64, 64)
    assert [config.episode_case(i)[0] for i in range(5)] == list(config.scenarios)
    seeds = {config.episode_case(i)[1] for i in range(1010)}
    assert seeds == set(range(1000, 2000))
    assert {seed for _, seed in config.validation_cases()} == set(range(500, 505))
    assert seeds.isdisjoint(range(42, 47))
    assert config.episode_case(4) == config.episode_case(4)
    assert replace(config, training_seed=15).episode_case(4) == config.episode_case(4)


@pytest.mark.parametrize("change", [
    {"traffic_seed_start": 42}, {"validation_seed_start": 1000}, {"cpu_threads": 0},
    {"total_steps": 31}, {"checkpoint_interval": 7}, {"learning_starts": 32},
    {"exploration_fraction": float("nan")}, {"exploration_final_eps": 1.2}, {"net_arch": (64, 0)},
    {"fairness_weight": float("inf")}, {"scenarios": ("balanced_traffic", "balanced_traffic")},
])
def test_invalid_configuration_is_rejected(change):
    with pytest.raises(ValueError):
        small_config(**change)


@pytest.mark.parametrize(("controller_id", "inputs"), [("standard_dqn", 36), ("human_centric_dqn", 44)])
def test_cpu_architecture_and_fairness_configuration(controller_id, inputs, tmp_path):
    pytest.importorskip("stable_baselines3")
    import torch
    from stable_baselines3.common.vec_env import DummyVecEnv
    from reinforcement_learning.training.environment import ScenarioMixEnv, fairness_config, objective
    from reinforcement_learning.training.train import create_model

    config = small_config()
    env = ScenarioMixEnv(controller_id, config, tmp_path)
    vec = DummyVecEnv([lambda: env])
    try:
        model = create_model(config, vec)
        layers = [layer for layer in model.q_net.modules() if isinstance(layer, torch.nn.Linear)]
        assert [(layer.in_features, layer.out_features) for layer in layers] == [(inputs, 64), (64, 64), (64, 3)]
        assert model.device.type == "cpu"
        assert env.action_space.n == 3 and objective(controller_id, config).observation_profile == MODEL_PROFILES[controller_id]
        assert fairness_config(controller_id, config).enabled == (controller_id == "human_centric_dqn")
        assert not fairness_config(controller_id, replace(config, human_fairness_enabled=False)).enabled
        obs = np.zeros(inputs, dtype=np.float32)
        assert model.predict(obs, deterministic=True)[0].item() in range(3)
    finally:
        vec.close()


def test_short_cpu_training_checkpoint_and_resume_match_uninterrupted(tmp_path, monkeypatch):
    pytest.importorskip("stable_baselines3")
    from stable_baselines3 import DQN
    from reinforcement_learning.training.train import sha256, train
    from simulation.adapters import SumoSimulation

    processes = []
    start = SumoSimulation.start

    def record_process(sim):
        snapshot = start(sim)
        processes.append(sim._conn._process)
        return snapshot

    monkeypatch.setattr(SumoSimulation, "start", record_process)
    config = small_config()
    continuous = tmp_path / "continuous"
    interrupted = tmp_path / "interrupted"
    reference = train(continuous, "standard_dqn", config)
    partial = train(interrupted, "standard_dqn", config, stop_after=8)
    assert partial["step"] == partial["replay_size"] == 8
    assert partial["episode_actions"]  # Reconstruct a real in-flight SUMO episode.
    with pytest.raises(ValueError, match="original"):
        train(interrupted, "standard_dqn", replace(config, training_seed=8), resume=True)
    actual = train(interrupted, "standard_dqn", config, resume=True)
    assert actual["checkpoint_loads"] == 1 and actual["weights_changed"]
    assert actual["final_weight_hash"] == reference["final_weight_hash"]
    assert actual["steps"] == actual["replay_size"] == 32 and actual["updates"] > 0
    assert actual["exploration_rate"] == pytest.approx(config.exploration_final_eps)
    for room in (continuous, interrupted):
        for filename in ("steps.csv", "episodes.csv", "learning.csv", "validation.csv", "experiment_notes.md"):
            assert (room / filename).stat().st_size > 0
    for filename in ("steps.json", "episodes.json", "learning.json", "validation.json"):
        assert json.loads((interrupted / filename).read_text()) == json.loads((continuous / filename).read_text())
    card = ModelCard.load(interrupted / "best")
    assert card.validate("standard_v1", 2).size == 36
    assert card.training["model_sha256"] == sha256(interrupted / "best" / card.model_file)
    assert card.training["steps"] > config.learning_starts
    assert {row["traffic_seed"] for row in card.training["validation"]} == {500, 501}
    saved = DQN.load(interrupted / "last/model.zip", device="cpu")
    saved.load_replay_buffer(interrupted / "checkpoints/step-000000032/replay.pkl")
    actions = [event["requested_action"] for event in json.loads((interrupted / "steps.json").read_text())]
    assert saved.replay_buffer.actions[:32, 0, 0].tolist() == actions
    assert np.isfinite(saved.replay_buffer.rewards[:32]).all()
    assert processes and all(proc.poll() is not None for proc in processes)

    replay = interrupted / "checkpoints/step-000000032/replay.pkl"
    with replay.open("ab") as stream:
        stream.write(b"corrupt suffix")
    with pytest.raises(ValueError, match="checksum mismatch"):
        train(interrupted, "standard_dqn", config, resume=True)
