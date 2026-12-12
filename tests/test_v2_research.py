from dataclasses import replace

import numpy as np
import pytest
import torch

from experiments.final_analysis import PERSON
from experiments.final_evaluation import CONTROLLERS, verify_models
from experiments.v2_analysis import compare, priority_summary
from experiments.v2_study import DEV, FINAL, TRAIN, VALIDATION, matrix
from reinforcement_learning.agents.v2_algorithms import PriorityReplay, double_next_values
from reinforcement_learning.rewards.v2 import V2Reward
from reinforcement_learning.training.v2_study import RECIPES, training_case
from simulation.adapters.models import (ApproachState, ControlMode, IntersectionState, PhaseKind,
                                        SignalState, SimulationSnapshot, ThroughputState, VehicleState)
from simulation.controllers.base import StepContext, TrafficController
from simulation.controllers.research_v2 import AdaptiveV2, ApproachPressure, ApproachPressureConfig, VehicleFairnessConfig, queue_risks
from simulation.controllers.safety import SafetyTimings
from simulation.environment.actions import Action, ActionSpace
from simulation.environment.observation import build_observation, get_schema
from simulation.environment.signals import RewardSignals
from simulation.metrics.collector import MetricsCollector


def context(t=80, wait=80, passengers=40):
    vehicle = VehicleState("bus", "bus", "bus", passengers, 0, 0, 0, 0, wait, "west_in", "west_in_0", "west", 100)
    approaches = {
        name: ApproachState(name, int(name == "west"), passengers if name == "west" else 0,
                            int(name == "west"), 0, wait if name == "west" else 0, 0)
        for name in ("north", "south", "east", "west")
    }
    signal = SignalState("center", ControlMode.MANAGED, PhaseKind.GREEN, 0, "north-south-green", "", 20, None)
    state = IntersectionState("center", approaches, wait, signal, False, [], [], ThroughputState(1, 1, 0, 0))
    snapshot = SimulationSnapshot(t, t, 2000, 2, 1, 1, [vehicle], state)
    collector = MetricsCollector(tuple(approaches))
    collector.observe(snapshot, wait)
    return StepContext(snapshot, collector, SafetyTimings())


class KeepPolicy(TrafficController):
    controller_id = "test_keep"

    def decide(self, observation, now):
        return replace(ActionSpace.to_decision(Action.KEEP, observation.signal), proposed_action=0)


def test_frozen_seed_partitions_and_matrix():
    for a, b in ((TRAIN, DEV), (TRAIN, VALIDATION), (TRAIN, FINAL), (DEV, VALIDATION), (DEV, FINAL), (VALIDATION, FINAL)):
        assert set(a).isdisjoint(b)
    six = (*CONTROLLERS, "pressure", "candidate")
    specs = matrix(six, FINAL, both=True, variants=True)
    assert len({s.identity for s in specs}) == 720
    assert sum(s.ambulance_priority for s in specs) == 120
    assert {s.seed for s in specs} == set(FINAL)
    assert verify_models()
    for name in ("mixed_v3", "randomized", "curriculum"):
        visits = [training_case(index, RECIPES[name])[1] for index in range(3000)]
        assert set(visits) <= set(TRAIN)


def test_vehicle_queue_risk_distinguishes_passengers_and_age():
    c = context()
    north, west = queue_risks(c, KeepPolicy().phase_groups)
    assert north.vehicles == north.max_wait == 0
    assert (west.vehicles, west.stopped, west.people, west.ready) == (1, 1, 40, 1)
    assert west.p95_wait == west.max_wait == west.consecutive == 80
    assert (west.over60, west.over90, west.over120) == (1, 0, 0)


def test_vehicle_fairness_on_a_settled_green_and_cooldown():
    controller = AdaptiveV2(KeepPolicy(), ApproachPressure(ApproachPressureConfig()),
                            "vehicle_shield", VehicleFairnessConfig())
    c = context()
    controller.on_step(c)
    first = controller.decide(c.snapshot.intersection, 80)
    assert first.phase == "east-west-green"
    assert first.proposed_action == 0 and first.fairness_intervention.applied_action == 2
    assert controller.last_decision_data["strategy"] == "vehicle_fairness"
    assert not controller.decide(c.snapshot.intersection, 85).fairness_intervention
    assert controller.decide(c.snapshot.intersection, 95).fairness_intervention


def test_vehicle_fairness_preserves_clearance():
    controller = AdaptiveV2(KeepPolicy(), ApproachPressure(ApproachPressureConfig()), "vehicle_shield",
                            VehicleFairnessConfig())
    c = context()
    signal = replace(c.snapshot.intersection.signal, kind=PhaseKind.YELLOW, target_phase_index=3)
    controller.on_step(c)
    assert controller.decide(replace(c.snapshot.intersection, signal=signal), 80).phase is None


def test_pressure_and_v3_features_use_only_observed_state():
    c = context()
    policy = ApproachPressure(ApproachPressureConfig(passenger_weight=1))
    policy.on_step(c)
    decision = policy.decide(c.snapshot.intersection, 80)
    assert decision.phase == "east-west-green"
    schema = get_schema("trafficmind_v3")
    obs = build_observation(schema, c)
    assert schema.size == 57 and len(obs.normalized) == schema.size
    assert obs.as_dict(schema)["group.east_west.over60_share"] == 1
    assert get_schema("standard_v1").schema_id == "standard_v1:0596199b0360"
    assert get_schema("human_centric_v1").schema_id == "human_centric_v1:afb8dc31d8f7"


def test_options_reward_counts_blocked_and_tail():
    x = RewardSignals(5, 10, 40, 8, {"north": 8}, {}, 0, 0, 0, 0, 90, 90, 2, 6, 30, 0,
                      0, False, False, None, False, 90)
    baseline = V2Reward("person")(x)
    tail = V2Reward("tail")(x)
    balanced = V2Reward("dynamic")(replace(x, queue_vehicles_by_approach={"north": 4, "east": 4}))
    assert baseline.blocked_waiting_cost == 30 and baseline.network_waiting_cost == 40
    assert tail.fairness_penalty == 5 and tail.vehicle_regularization == 32
    assert V2Reward("dynamic")(x).reward < balanced.reward


def test_double_dqn_uses_online_selection():
    online = torch.tensor([[4., 3., 0.], [1., 2., 3.]])
    target = torch.tensor([[1., 8., 2.], [7., 2., 4.]])
    assert double_next_values(online, target).tolist() == [[1.], [4.]]


def test_priority_replay_sampling_and_weights():
    from gymnasium.spaces import Box, Discrete

    replay = PriorityReplay(8, Box(0, 1, (2,), dtype=np.float32), Discrete(3), device="cpu")
    for i in range(4):
        observation = np.ones((1, 2), dtype=np.float32) * i / 4
        replay.add(observation, observation, np.array([0]), np.array([0]), np.array([False]), [{}])
    replay.update_priorities(np.array([0, 1]), np.array([.1, 10.]))
    _, indices, weights = replay.weighted_sample(64, None, .4)
    assert len(indices) == 64 and np.max(indices) < 4
    assert weights.shape == (64, 1) and torch.all((0 < weights) & (weights <= 1))


def row(controller, seed, value, route="abc", priority=False, scenario="unbalanced_traffic"):
    return {"status": "success", "scenario_id": scenario, "seed": seed, "duration_s": 300,
            "demand_fingerprint": "fp", "route_file_sha256": route, "controller_id": controller,
            "ambulance_priority": priority, "metrics": {"waiting": {"mean_person_waiting_s": value}}}


def test_seed_clustered_bootstrap_and_joins():
    rows = [row("a", 6000, 10), row("b", 6000, 8),
            row("a", 6001, 15), row("b", 6001, 10),
            row("a", 6002, 30), row("b", 6002, 5, route="different")]
    paired = compare(rows, ("a", "b"), PERSON, "a")
    assert paired["cohorts"] == 2
    assert paired["rows"]["b"]["improvement_pct"] == 28
    assert paired["rows"]["b"]["difference"]["ci95"] == [-5, -2]


def test_zero_ambulance_reference_has_absolute_difference_only():
    rows = [row("a", 6000, 0, scenario="ambulance_emergency"), row("a", 6000, 1, priority=True, scenario="ambulance_emergency")]
    result = priority_summary(rows, "a", PERSON)
    assert result["difference"]["mean"] == 1 and result["improvement_pct"] is None
