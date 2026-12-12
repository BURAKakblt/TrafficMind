from dataclasses import replace
import json

from fastapi.testclient import TestClient
import pytest

from backend.core.config import Settings
from backend.main import create_app
from reinforcement_learning.agents import inference
from reinforcement_learning.training.config import TrainingConfig
from reinforcement_learning.training.environment import make_episode
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.registry import ControllerUnavailableError, create_controller, describe_controllers
from simulation.controllers.runner import ControlledSession
from simulation.scenarios import build_settings, get_scenario, planned_demand

MODES = ("fixed_time", "density_based", *inference.PACKAGES)


@pytest.mark.parametrize("controller,size", [("standard_dqn", 36), ("human_centric_dqn", 44)])
def test_release_cpu_model(controller, size):
    instance = create_controller(controller)
    assert instance.schema.size == size
    assert instance.model.model.device.type == "cpu"
    assert instance.model.predict([0] * size) == instance.model.predict([0] * size) in range(3)
    assert instance.fairness.config.enabled == (controller == "human_centric_dqn")
    assert instance.fairness.config.max_unserved_s == 90
    assert instance.public_model_details()["checkpoint"] == 30000
    assert instance.public_model_details()["training_budget"] == 100000
    with pytest.raises(ValueError, match="5 saniye"):
        create_controller(controller, {"decision_interval_s": 6})
    with pytest.raises(ValueError, match="onaylı"):
        create_controller(controller, {"model_dir": "../../tmp"})


def test_package_missing_corrupt_and_incompatible(tmp_path, monkeypatch):
    name = "standard_dqn"
    original = inference.MODELS_ROOT / name / "final" / inference.RELEASE
    directory = tmp_path / name / "final" / inference.RELEASE
    directory.mkdir(parents=True)
    monkeypatch.setattr(inference, "MODELS_ROOT", tmp_path)
    with pytest.raises(ControllerUnavailableError, match="model card not found"):
        create_controller(name)
    card = json.loads((original / "model_card.json").read_text())
    for key in ("observation_schema_id", "action_space_id", "controller_id", "framework"):
        (directory / "model_card.json").write_text(json.dumps({**card, key: "wrong"}))
        with pytest.raises(ControllerUnavailableError, match="Model kartı"):
            create_controller(name)
    (directory / "model_card.json").write_text(json.dumps(card))
    with pytest.raises(ControllerUnavailableError, match="model.zip bulunamadı"):
        create_controller(name)
    (directory / "model.zip").write_bytes(b"damaged model")
    with pytest.raises(ControllerUnavailableError, match="SHA-256"):
        create_controller(name)
    (directory / "model.zip").unlink()
    (directory / "model.zip").symlink_to(original / "model.zip")
    with pytest.raises(ControllerUnavailableError, match="bağlantı"):
        create_controller(name)
    assert create_controller("fixed_time").controller_id == "fixed_time"


def test_unavailable_rl_dependency_leaves_classical_modes(monkeypatch):
    import builtins

    inference._policy.cache_clear()
    real_import = builtins.__import__

    def without_sb3(name, *args, **kwargs):
        if name == "stable_baselines3":
            raise ImportError("SB3 absent")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", without_sb3)
    catalog = {row["controller_id"]: row for row in describe_controllers()}
    assert all(catalog[name]["available"] for name in MODES[:2])
    assert all(not catalog[name]["available"] for name in MODES[2:])
    assert all("RL bağımlılıkları" in catalog[name]["unavailable_reason"] for name in MODES[2:])


@pytest.mark.parametrize("name", MODES)
def test_release_rest_and_websocket(tmp_path, name):
    with TestClient(create_app(Settings(results_root=tmp_path))) as client:
        assert len(client.get("/api/scenarios").json()["scenarios"]) == 5
        with client.websocket_connect("/ws/simulation") as stream:
            assert stream.receive_json()["type"] == "hello"
            start = client.post("/api/simulation/start", json={
                "scenario_id": "balanced_traffic", "controller_id": name, "seed": 610,
                "duration_s": 20, "speed": 10,
            })
            assert start.status_code == 200, start.text
            assert start.json()["config"]["ambulance_priority"] == (name in inference.PACKAGES)
            paused = client.post("/api/simulation/pause").json()
            assert paused["state"] == "paused"
            paused_frame = client.get("/api/simulation/state").json()
            assert (paused_frame["time_s"], paused_frame["state"]) == (paused["time_s"], "paused")
            assert client.patch("/api/simulation/speed", json={"speed": 30}).status_code == 200
            assert client.post("/api/simulation/resume").json()["state"] == "running"
            observed = None
            for _ in range(100):
                message = stream.receive_json()
                if message["type"] == "frame" and message["payload"]["time_s"] > 0:
                    observed = message["payload"]
                if message["type"] == "completed":
                    break
            assert observed is not None
            assert len(observed["signal"]["state"]) == 12
            decision = observed["policy_decision"]
            if name in inference.PACKAGES:
                assert decision["controller_id"] == name
                assert decision["time_s"] % 5 == 0
                assert decision["proposed_action"] in range(3)
            else:
                assert decision is None
            assert client.get("/api/simulation/metrics").json()["final"]
            assert client.post("/api/simulation/reset", json={"restart": True}).status_code == 200
            assert client.post("/api/simulation/stop").json()["state"] == "stopped"
            assert client.post("/api/simulation/reset").json()["state"] == "idle"


@pytest.mark.parametrize("name", inference.PACKAGES)
def test_release_gym_and_live_parity(tmp_path, name):
    controller = create_controller(name)
    config = replace(TrainingConfig(), duration_s=230, fast_start=True)
    scenario = get_scenario("ambulance_emergency").with_overrides(seed=619, duration_s=230)
    with make_episode(name, config, scenario.scenario_id, tmp_path) as gym:
        obs, _ = gym.reset(options={"traffic_seed": 619})
        done = False
        while not done:
            obs, _, terminated, truncated, _ = gym.step(controller.model.predict(obs))
            done = terminated or truncated
        report = gym.get_metrics().to_dict()
    with ControlledSession(build_settings(scenario, tmp_path, connect_retry_interval_s=0.025), controller,
                           EmergencyPriorityConfig(), planned_demand(scenario)) as live:
        snapshot = live.start()
        priority_event = False
        while snapshot.time_s < 230:
            snapshot = live.step()
            event = live.last_policy_decision
            if event and event.ambulance_priority:
                priority_event = True
                assert event.proposed_action is None
        actual = live.report().to_dict()
    assert priority_event
    actual["run"]["wall_clock_s"] = None
    assert actual == report
