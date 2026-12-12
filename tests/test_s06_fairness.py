from dataclasses import dataclass, replace
from itertools import groupby
import json
from unittest.mock import patch

import pytest

from backend.core.config import Settings
from backend.main import create_app
from backend.services.simulation_manager import log as backend_log
from experiments.execution import execute
from experiments.spec import ExperimentSpec
from reinforcement_learning.rewards import HumanCentricReward
from simulation.adapters.models import PhaseKind
from simulation.controllers.base import ControlContext
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.learned import LearnedPolicyController, ModelCard
from simulation.controllers.registry import CONTROLLERS, ControllerSpec
from simulation.controllers.runner import ControlledSession
from simulation.controllers.safety import SignalPhase
from simulation.environment import ACTION_SPACE_ID, HUMAN_CENTRIC_V1, Action, EnvConfig, FairnessConfig
from simulation.environment.fairness import FairnessGuard
from simulation.scenarios import AmbulanceEvent, build_settings, get_scenario, planned_demand
from tests.test_b07_metrics import snapshot
from tests.test_b09_backend import wait_for

NORTH_SOUTH = "north-south-green"
EAST_WEST = "east-west-green"
PHASES = (SignalPhase(0, NORTH_SOUTH, "g", 30), SignalPhase(3, EAST_WEST, "g", 30))


def intersection(*, east_queue=1, kind=PhaseKind.GREEN, target=None):
    state = snapshot(0, []).intersection
    empty = state.approaches["north"]
    approaches = {name: replace(empty, approach=name) for name in ("north", "south", "east", "west")}
    approaches["east"] = replace(approaches["east"], queue_vehicles=east_queue)
    signal = replace(state.signal, phase_name=NORTH_SOUTH, kind=kind, target_phase_index=target)
    return replace(state, approaches=approaches, signal=signal)


def test_hard_threshold_no_duplicate_action_reset_and_disable():
    state = intersection()
    guard = FairnessGuard(FairnessConfig(enabled=True))
    guard.observe(state, 10)
    assert guard.decide(Action.KEEP, state, 99.9).fairness_intervention is None
    intervention = guard.decide(Action.KEEP, state, 100)
    event = intervention.fairness_intervention
    assert intervention.phase == EAST_WEST
    assert (event.time_s, event.unserved_s, event.proposed_action, event.applied_action) == (100, 90, 0, 2)
    assert guard.decide(Action.EAST_WEST_GREEN, state, 101).fairness_intervention is None
    guard.observe(intersection(east_queue=0), 102)
    guard.observe(state, 103)
    assert guard.decide(Action.KEEP, state, 104).fairness_intervention is None
    guard.reset()
    assert guard.decide(Action.KEEP, state, 1000).fairness_intervention is None
    off = FairnessGuard(FairnessConfig(enabled=False))
    off.observe(state, 10)
    assert off.decide(Action.KEEP, state, 100).phase == NORTH_SOUTH


def test_clearance_protects_overdue_destination_without_restarting_transition():
    guard = FairnessGuard(FairnessConfig(enabled=True, max_unserved_s=2))
    guard.attach(ControlContext(PHASES, ()))
    guard.observe(intersection(), 1)
    clearance = intersection(kind=PhaseKind.ALL_RED, target=3)
    decision = guard.decide(Action.NORTH_SOUTH_GREEN, clearance, 3)
    assert decision.phase is None
    assert decision.fairness_intervention.reason == "preserve_overdue_clearance_target"
    assert decision.fairness_intervention.applied_action == Action.KEEP
    assert guard.decide(Action.KEEP, clearance, 3).fairness_intervention is None
    other_target = intersection(kind=PhaseKind.YELLOW, target=0)
    assert guard.decide(Action.NORTH_SOUTH_GREEN, other_target, 3).fairness_intervention is None


@pytest.mark.parametrize("threshold", [0, -1, float("nan"), float("inf"), True, "90"])
def test_invalid_fairness_config(threshold):
    with pytest.raises(ValueError, match="max_unserved_s"):
        FairnessConfig(max_unserved_s=threshold)


def test_fairness_toggle_requires_boolean():
    with pytest.raises(ValueError, match="boolean"):
        FairnessConfig(enabled="false")


class HoldNorthPolicy:
    def predict(self, _observation):
        return int(Action.NORTH_SOUTH_GREEN)


def learned(fairness, interval, policy=None):
    card = ModelCard("scripted", "scripted", "human_centric_v1", HUMAN_CENTRIC_V1.schema_id, ACTION_SPACE_ID,
                     "-", "none", interval)
    return LearnedPolicyController(policy if policy is not None else HoldNorthPolicy(), card, fairness=fairness)


@pytest.mark.parametrize("priority_enabled", [False, True])
def test_training_live_parity_with_interventions_and_ambulance(priority_enabled, tmp_path):
    pytest.importorskip("gymnasium")
    from reinforcement_learning.environments.gym_env import TrafficMindGymEnv

    fairness = FairnessConfig(enabled=True, max_unserved_s=2)
    priority = EmergencyPriorityConfig(enabled=priority_enabled)
    ambulances = (AmbulanceEvent("north", 40),)
    config = EnvConfig(
        scenario_id="ambulance_emergency", duration_s=100, decision_interval_s=1, fairness=fairness,
        observation_profile="human_centric_v1", ambulance_priority=priority,
        scenario_overrides={"ambulances": ambulances}, output_dir=tmp_path,
    )
    scenario = get_scenario(config.scenario_id).with_overrides(duration_s=100, seed=42, ambulances=ambulances)

    def gym_run():
        with TrafficMindGymEnv(config, reward_fn=HumanCentricReward()) as env:
            env.reset(seed=42)
            results = []
            while True:
                _, reward, terminated, truncated, info = env.step(Action.NORTH_SOUTH_GREEN)
                results.append((reward, info))
                if terminated or truncated:
                    return results, info["metrics"]

    training, report = gym_run()
    assert (training, report) == gym_run()
    steps = [info for _, info in training]
    interventions = [info["fairness_intervention"] for info in steps if info["fairness_intervention"]]
    assert interventions
    assert any(i["reason"] == "preserve_overdue_clearance_target" for i in interventions)
    assert any(info["request_status"] == "queued" for info in steps if info["fairness_intervention"])
    overridden = [info for info in steps if info["emergency_override_at_decision"]]
    assert bool(overridden) is priority_enabled
    assert all(info["fairness_intervention"] is None and info["requested_phase"] == NORTH_SOUTH for info in overridden)

    with ControlledSession(
        build_settings(scenario, tmp_path), learned(fairness, 1), priority, planned_demand(scenario),
    ) as session:
        session.start()
        for info in steps:
            state = session.step().intersection.signal
            assert (state.kind.value, state.phase_name, state.elapsed_s, state.target_phase_index,
                    state.pending_phase_index) == tuple(info["signal_after"][key] for key in (
                        "kind", "phase", "elapsed_s", "target_phase_index", "pending_phase_index",
                    ))
        live_report = session.report().to_dict()
        assert [event.to_dict() for event in session.fairness_interventions] == interventions
    for result in (report, live_report):
        result["run"].pop("wall_clock_s")
    assert report == live_report

    stages = [(kind, len(list(states))) for kind, states in groupby(i["signal_after"]["kind"] for i in steps)]
    next_stage = {"green": "yellow", "yellow": "all_red", "all_red": "green"}
    required = {"green": 10, "yellow": 4, "all_red": 2}
    for (kind, seconds), (following, _) in zip(stages, stages[1:]):
        assert seconds >= required[kind] and following == next_stage[kind]


def test_fairness_ablation_on_same_script_and_demand(tmp_path):
    scenario = get_scenario("public_transport_heavy").with_overrides(duration_s=240, seed=42)
    settings = build_settings(scenario, tmp_path)
    summaries = {}
    for enabled in (False, True):
        with ControlledSession(
            settings, learned(FairnessConfig(enabled=enabled), 5), planned=planned_demand(scenario),
        ) as session:
            snapshot_at_end = session.start()
            while snapshot_at_end.time_s < scenario.duration_s:
                snapshot_at_end = session.step()
            report = session.report()
            events = session.fairness_interventions
            summaries[enabled] = session.switches
            if enabled:
                assert events and min(event.unserved_s for event in events) >= 90
            else:
                assert not events
            print(
                f"public_transport_heavy hard={enabled}: switches={session.switches}, events={len(events)}, "
                f"vehicle_s={report.waiting.total_vehicle_waiting_s}, person_s={report.waiting.total_person_waiting_s}, "
                f"p95_s={report.fairness.p95_vehicle_waiting_s}, "
                f"crossed={report.throughput.crossed_vehicles}"
            )
    assert summaries[False] == 0 < summaries[True]


@pytest.mark.parametrize("scenario_id", ["public_transport_heavy", "unbalanced_traffic"])
def test_early_intervention_can_add_switches_to_a_policy_that_already_serves_both_axes(scenario_id, tmp_path):
    class AlternatingPolicy:
        def __init__(self):
            self.decisions = 0

        def predict(self, _observation):
            action = (Action.NORTH_SOUTH_GREEN, Action.EAST_WEST_GREEN)[(self.decisions // 6) % 2]
            self.decisions += 1
            return int(action)

    scenario = get_scenario(scenario_id).with_overrides(duration_s=240, seed=42)
    settings = build_settings(scenario, tmp_path)
    comparisons = []
    for config in (FairnessConfig(), FairnessConfig(enabled=True), FairnessConfig(enabled=True, max_unserved_s=8)):
        with ControlledSession(
            settings, learned(config, 5, AlternatingPolicy()), planned=planned_demand(scenario),
        ) as session:
            state = session.start()
            while state.time_s < scenario.duration_s:
                state = session.step()
            report = session.report()
            measurements = (
                session.switches, len(session.fairness_interventions), report.waiting.total_person_waiting_s,
                report.waiting.total_vehicle_waiting_s, report.throughput.crossed_vehicles,
            )
            comparisons.append(measurements)
            print(f"{scenario_id} alternating hard={config.enabled} max_unserved_s={config.max_unserved_s}: "
                  f"switches, events, person_s, vehicle_s, crossed={measurements}")
    disabled, default, early = comparisons
    assert disabled == default
    assert early[0] > default[0] and early[1] > 0


@dataclass(frozen=True)
class StubConfig:
    max_unserved_s: float = 3


def test_live_api_and_experiment_record_the_same_interventions(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    controller_id = "fairness_test_scripted"

    def factory(config):
        controller = learned(FairnessConfig(enabled=True, max_unserved_s=config.max_unserved_s), 1)
        controller.controller_id = controller_id
        return controller

    monkeypatch.setitem(CONTROLLERS, controller_id, ControllerSpec(
        controller_id, "Scripted fairness test", "Test-only policy", StubConfig, factory,
    ))
    with TestClient(create_app(Settings(results_root=tmp_path))) as client, patch.object(backend_log, "info") as log:
        response = client.post("/api/simulation/start", json={
            "scenario_id": "public_transport_heavy",
            "controller_id": controller_id, "duration_s": 55, "seed": 42, "speed": 100,
        })
        assert response.status_code == 200, response.text
        assert wait_for(client, {"completed", "error"})["state"] == "completed"

    recorded = execute(ExperimentSpec("public_transport_heavy", controller_id, 42, 55))
    interventions = recorded["control"]["fairness_interventions"]
    assert interventions
    assert [
        json.loads(call.args[1]) for call in log.call_args_list if call.args[0] == "fairness intervention %s"
    ] == interventions
