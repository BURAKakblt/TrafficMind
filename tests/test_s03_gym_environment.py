from dataclasses import replace
import json

import numpy as np
import pytest

from simulation.adapters import SumoSimulation
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.learned import LearnedPolicyController, ModelCard
from simulation.controllers.runner import ControlledSession
from simulation.environment import ACTION_SPACE_ID, ActionSpace, EnvConfig, InvalidActionError, RewardSignals, get_schema
from simulation.metrics.collector import MetricsCollector
from simulation.scenarios import AmbulanceEvent, build_settings, get_scenario, planned_demand

gym = pytest.importorskip("gymnasium")

from gymnasium.utils.env_checker import check_env

from reinforcement_learning.environments.gym_env import TrafficMindGymEnv


def temporary_reward(signals: RewardSignals) -> float:
    return -signals.vehicle_waiting_delta_s


@pytest.mark.parametrize(("profile", "size"), [("standard_v1", 36), ("human_centric_v1", 44)])
def test_gym_contract_and_random_episode(profile, size, tmp_path):
    config = EnvConfig(observation_profile=profile, duration_s=30, output_dir=tmp_path)
    with TrafficMindGymEnv(config, reward_fn=temporary_reward) as env:
        check_env(env, skip_render_check=True)  # Only headless rendering is supported.
        observation, reset_info = env.reset(seed=42)
        assert isinstance(env.observation_space, gym.spaces.Box)
        assert observation.shape == (size,)
        assert observation.dtype == np.float32
        assert np.all(env.observation_space.low == 0) and np.all(env.observation_space.high == 1)
        assert env.observation_space.contains(observation)
        assert reset_info["observation_profile"] == profile
        assert reset_info["decision_interval_s"] == 5
        assert reset_info["action_space_id"] == "two_phase_v1"
        assert isinstance(env.action_space, gym.spaces.Discrete)
        assert env.action_space.n == 3 and env.action_space.start == 0
        assert env.render() is None and env.render_mode is None
        env.action_space.seed(19)
        for index in range(6):
            action = env.action_space.sample()
            observation, reward, terminated, truncated, info = env.step(action)
            assert env.observation_space.contains(observation)
            assert info["decision_time_s"] == index * 5
            assert info["requested_action"] == int(action)
            assert type(reward) is float and reward == -info["reward_signals"]["vehicle_waiting_delta_s"]
            assert not terminated and truncated == (index == 5)
            json.dumps(info, allow_nan=False)
        assert info["metrics"]["run"]["steps"] == 30


@pytest.mark.parametrize("profile", ["standard_v1", "human_centric_v1"])
def test_sb3_checker(profile, tmp_path):
    sb3_checker = pytest.importorskip("stable_baselines3.common.env_checker")
    config = EnvConfig(observation_profile=profile, duration_s=60, output_dir=tmp_path)
    with TrafficMindGymEnv(config, reward_fn=temporary_reward) as env:
        sb3_checker.check_env(env)


def test_action_validation_and_keep_cancels_pending_request(tmp_path):
    config = EnvConfig(invalid_action="keep", output_dir=tmp_path)
    with TrafficMindGymEnv(config, reward_fn=temporary_reward) as env:
        env.reset(seed=42)
        for action in (-1, 3, True, np.bool_(False), 1.0, 1.9, np.float32(2), "1", None, np.array(1)):
            with pytest.raises(InvalidActionError, match="valid ids are 0..2"):
                env.step(action)
        assert env.get_metrics().run.steps == 0
        _, _, _, _, queued = env.step(np.int64(2))
        assert queued["request_status"] == "queued"
        assert queued["requested_phase"] == "east-west-green"
        _, _, _, _, kept = env.step(np.int32(0))
        assert kept["requested_phase"] == "north-south-green"
        assert kept["signal_after"]["pending_phase_index"] is None


def test_time_limit_truncates_and_natural_end_terminates(tmp_path):
    config = EnvConfig(duration_s=12, decision_interval_s=7, output_dir=tmp_path)
    with TrafficMindGymEnv(config, reward_fn=temporary_reward) as env:
        env.reset(seed=42)
        assert env.step(0)[2:4] == (False, False)
        _, _, terminated, truncated, info = env.step(1)
        assert (terminated, truncated) == (False, True)
        assert info["reward_signals"]["interval_s"] == 5
        assert info["metrics"]["run"]["simulated_s"] == 12
        with pytest.raises(RuntimeError, match="call reset"):
            env.step(0)

    empty = replace(config, duration_s=30, scenario_overrides={"density": 0.000001})
    with TrafficMindGymEnv(empty, reward_fn=temporary_reward) as env:
        _, reset_info = env.reset(seed=42)
        assert reset_info["planned_vehicles"] == 0
        _, _, terminated, truncated, info = env.step(0)
        assert (terminated, truncated) == (True, False)
        assert info["metrics"]["run"]["simulated_s"] == 1


def test_reproducible_traffic_independent_from_gym_rng(tmp_path):
    config = EnvConfig(traffic_seed=314, duration_s=25, output_dir=tmp_path)
    actions = [2, 2, 1, 1, 0]
    with TrafficMindGymEnv(config, reward_fn=temporary_reward) as env:
        _, config_info = env.reset()
        assert config_info["traffic_seed"] == 314
        first, info = env.reset(seed=91, options={"traffic_seed": np.int64(42)})
        assert env.np_random_seed == 91 and info["traffic_seed"] == 42
        expected = [env.step(action) for action in actions]
        second, repeated = env.reset(seed=92, options={"traffic_seed": 42})
        assert env.np_random_seed == 92 and repeated == info
        np.testing.assert_array_equal(first, second)
        for action, (expected_observation, *expected_values) in zip(actions, expected):
            observation, *values = env.step(action)
            np.testing.assert_array_equal(observation, expected_observation)
            assert values == expected_values
        _, seed_info = env.reset(seed=33)
        assert seed_info["traffic_seed"] == 33
        assert seed_info["demand_fingerprint"] != info["demand_fingerprint"]


def test_reset_close_and_reward_error_reap_sumo(tmp_path):
    def fail_reward(_signals):
        raise RuntimeError("test reward failure")

    config = EnvConfig(output_dir=tmp_path)
    with TrafficMindGymEnv(config, reward_fn=fail_reward) as env:
        env.reset(seed=42)
        first_process = env._environment._sim._conn._process
        assert first_process.poll() is None
        env.reset(seed=7)
        assert first_process.poll() is not None
        second_process = env._environment._sim._conn._process
        with pytest.raises(RuntimeError, match="test reward failure"):
            env.step(0)
        assert second_process.poll() is not None
        env.reset(seed=42)
        last_process = env._environment._sim._conn._process
    env.close()
    assert last_process.poll() is not None


def test_nonfinite_reward_and_unsupported_render_mode(tmp_path):
    with pytest.raises(ValueError, match="headless"):
        TrafficMindGymEnv(reward_fn=temporary_reward, render_mode="rgb_array")
    with TrafficMindGymEnv(EnvConfig(output_dir=tmp_path), reward_fn=lambda _: float("nan")) as env:
        env.reset(seed=42)
        with pytest.raises(ValueError, match="finite reward"):
            env.step(0)
        with pytest.raises(RuntimeError, match="call reset"):
            env.get_metrics()


def test_invalid_intervals_are_rejected():
    for interval in (0, -1, float("inf"), float("nan")):
        with pytest.raises(ValueError, match="decision_interval_s must be finite and > 0"):
            EnvConfig(decision_interval_s=interval)


def test_reset_error_reaps_started_sumo(tmp_path, monkeypatch):
    processes = []
    start = SumoSimulation.start

    def start_and_record(sim):
        snapshot = start(sim)
        processes.append(sim._conn._process)
        return snapshot

    def abort_reset(_collector, _snapshot, _dt):
        raise KeyboardInterrupt

    monkeypatch.setattr(SumoSimulation, "start", start_and_record)
    monkeypatch.setattr(MetricsCollector, "observe", abort_reset)
    with TrafficMindGymEnv(EnvConfig(output_dir=tmp_path), reward_fn=temporary_reward) as env:
        with pytest.raises(KeyboardInterrupt):
            env.reset(seed=42)
    assert len(processes) == 1 and processes[0].poll() is not None


@pytest.mark.parametrize("enabled", [False, True])
def test_priority_action_metadata(enabled, tmp_path):
    config = EnvConfig(
        scenario_id="ambulance_emergency",
        duration_s=85,
        scenario_overrides={"ambulances": (AmbulanceEvent("north", 40),)},
        ambulance_priority=EmergencyPriorityConfig(enabled=enabled),
        output_dir=tmp_path,
    )
    with TrafficMindGymEnv(config, reward_fn=temporary_reward) as env:
        _, reset_info = env.reset(seed=42)
        assert reset_info["ambulance_priority"] is enabled
        overridden = []
        while True:
            _, _, terminated, truncated, info = env.step(2)
            if info["emergency_override_at_decision"]:
                overridden.append(info)
            if terminated or truncated:
                break
        assert bool(overridden) is enabled
        for info in overridden:
            assert info["requested_action"] == 2 and info["applied_action"] == 1
            assert info["requested_phase"] == "north-south-green"
            assert info["reward_signals"]["emergency_override"]


@pytest.mark.parametrize("profile", ["standard_v1", "human_centric_v1"])
@pytest.mark.parametrize("priority_enabled", [False, True])
def test_gym_and_live_policy_match_through_ambulance_release(profile, priority_enabled, tmp_path, monkeypatch):
    duration = 110
    interval = 5
    ambulance = AmbulanceEvent("north", 40)
    priority = EmergencyPriorityConfig(enabled=priority_enabled)
    config = EnvConfig(
        scenario_id="ambulance_emergency", duration_s=duration, decision_interval_s=interval,
        observation_profile=profile, ambulance_priority=priority,
        scenario_overrides={"ambulances": (ambulance,)}, output_dir=tmp_path,
    )
    scenario = get_scenario(config.scenario_id).with_overrides(duration_s=duration, seed=42, ambulances=(ambulance,))

    def scripted_action(time_s):
        # Time-indexed, so an action skipped by the live policy cannot shift the script.
        return 2 if time_s < 60 else (0, 1, 2)[int(time_s // interval) % 3]

    traces = {"gym": {"requests": [], "signals": []}, "live": {"requests": [], "signals": []}}
    trace = traces["gym"]
    original_request = SumoSimulation.request_phase
    original_step = SumoSimulation.step

    def record_request(sim, phase):
        now = sim.time
        result = original_request(sim, phase)
        trace["requests"].append((now, phase, result.status.value))
        return result

    def record_step(sim, steps=1):
        snapshot = original_step(sim, steps)
        trace["signals"].append((snapshot.time_s, snapshot.intersection.signal))
        return snapshot

    monkeypatch.setattr(SumoSimulation, "request_phase", record_request)
    monkeypatch.setattr(SumoSimulation, "step", record_step)

    gym_decisions = {}
    with TrafficMindGymEnv(config, reward_fn=temporary_reward) as env:
        observation, _ = env.reset(seed=42)
        now = 0
        while True:
            action = scripted_action(now)
            next_observation, _, terminated, truncated, info = env.step(action)
            assert info["decision_time_s"] == now and info["requested_action"] == action
            gym_decisions[now] = (tuple(observation), info)
            now = info["time_s"]
            observation = next_observation
            if terminated or truncated:
                break
        assert now == duration
        gym_report = env.get_metrics().to_dict()

    trace = traces["live"]
    live_decisions = {}

    class ScriptedPolicy:
        def predict(self, observation):
            action = scripted_action(self.time_s)
            live_decisions[self.time_s] = (tuple(np.asarray(observation, dtype=np.float32)), action)
            return action

    class TimedLearnedController(LearnedPolicyController):
        def on_step(self, context):
            super().on_step(context)
            self.model.time_s = context.snapshot.time_s

    schema = get_schema(profile)
    card = ModelCard("scripted", "scripted", profile, schema.schema_id, ACTION_SPACE_ID, "-", "none", interval)
    controller = TimedLearnedController(ScriptedPolicy(), card)
    with ControlledSession(build_settings(scenario, tmp_path), controller, priority, planned_demand(scenario)) as live:
        snapshot = live.start()
        while snapshot.time_s < duration:
            snapshot = live.step()
        live_report = live.report().to_dict()
        ambulance_records = live.emergency_metrics()["ambulances"]

    overridden = {time for time, (_, info) in gym_decisions.items() if info["emergency_override_at_decision"]}
    assert bool(overridden) is priority_enabled
    if priority_enabled:
        released = ambulance_records[0]["priority_released_s"]
        assert released is not None and released % interval != 0  # Exercise off-grid release.
    expected_live = {
        time: (observation, info["requested_action"])
        for time, (observation, info) in gym_decisions.items() if time not in overridden
    }
    assert list(live_decisions) == list(expected_live)
    assert live_decisions == expected_live

    live_requests = {time: (phase, status) for time, phase, status in trace["requests"]}
    for time, (_, info) in gym_decisions.items():
        phase, status = live_requests.get(time, (None, None))
        applied = int(ActionSpace.action_for_phase(phase)) if time in overridden else live_decisions[time][1]
        assert (applied, phase, status) == (info["applied_action"], info["requested_phase"], info["request_status"])
    assert traces["gym"] == traces["live"]  # Includes every signal state, not just interval boundaries.
    for report in (gym_report, live_report):
        report["run"].pop("wall_clock_s")
    assert gym_report == live_report
