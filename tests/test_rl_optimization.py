from dataclasses import replace

import pytest

from reinforcement_learning.rewards import HumanCentricReward, StandardReward
from reinforcement_learning.training.config import TrainingConfig
from reinforcement_learning.training.environment import objective, validation_overrides
from reinforcement_learning.training.optimization import RECIPES, configurations, order, rank, shared_recipe, study_config
from simulation.adapters.models import PhaseKind
from simulation.controllers.base import StepContext
from simulation.controllers.learned import LearnedPolicyController, ModelCard, ModelCompatibilityError
from simulation.controllers.runner import ControlledSession
from simulation.controllers.safety import SafetyTimings
from simulation.environment import ACTION_SPACE_ID, EnvConfig, TrafficSignalEnv, build_observation, get_schema
from simulation.metrics import MetricsCollector
from simulation.scenarios import build_settings, get_scenario, planned_demand
from tests.test_b07_metrics import snapshot, vehicle
from tests.test_s04_s05_rewards import interval


@pytest.mark.parametrize(("target", "flags"), [(None, (0, 0)), (0, (1, 0)), (3, (0, 1))])
def test_v2_targets_and_entry_pressure_preserve_v1_contract(target, flags):
    source = snapshot(5, [vehicle("car", 0)], pending=("waiting-a", "waiting-b"))
    signal = replace(source.intersection.signal, phase_name="north-south-green:yellow", kind=PhaseKind.YELLOW,
                     target_phase_index=target)
    source = replace(source, intersection=replace(source.intersection, signal=signal))
    collector = MetricsCollector(("north", "south"))
    collector.observe(source, 4500.0)
    context = StepContext(source, collector, SafetyTimings())

    for family, size, legacy_id in (
        ("standard", 36, "standard_v1:0596199b0360"),
        ("human_centric", 44, "human_centric_v1:afb8dc31d8f7"),
    ):
        v1, v2 = get_schema(f"{family}_v1"), get_schema(f"{family}_v2")
        old, new = build_observation(v1, context), build_observation(v2, context)
        assert len(old.values) == size and old.schema_id == legacy_id
        assert len(new.values) == size + 3 and v1.schema_id != v2.schema_id
        assert new.as_dict(v2)["network.pending_vehicles"] == 2
        assert tuple(new.as_dict(v2)[key] for key in ("signal.target_north_south", "signal.target_east_west")) == flags
        assert old.normalized[v1.names.index("north.vehicle_waiting_s")] == 1.0
        assert new.normalized[v2.names.index("north.vehicle_waiting_s")] == 0.75
        card = ModelCard("test", "DQN", v2.profile, v2.schema_id, ACTION_SPACE_ID, "model.zip", "stable-baselines3")
        assert card.validate(v2.profile) == v2
        with pytest.raises(ModelCompatibilityError):
            card.validate(v1.profile)


def test_mixed_reward_cost_is_in_person_seconds_and_vehicle_ablation_is_pure():
    signals = interval(MetricsCollector(("north",)), snapshot(1, [vehicle("bus", 0, passengers=40)]))
    mixed = HumanCentricReward(vehicle_weight=1.25)(signals)
    assert mixed.network_waiting_cost == 40
    assert mixed.vehicle_regularization == 1.25
    assert mixed.raw_cost == 41.25 and mixed.reward == pytest.approx(-41.25 / 500)
    config = replace(study_config(), observation_version=2, human_reward="vehicle")
    ablation = objective("human_centric_dqn", config)
    assert isinstance(ablation, StandardReward)
    assert ablation.observation_profile == "human_centric_v2"
    assert ablation(signals).raw_cost == 1


def test_validation_panels_never_overlap_or_match_training_seed_range():
    tuned, confirmation = study_config(), study_config(560)
    assert len(tuned.validation_cases()) == len(confirmation.validation_cases()) == 15
    seeds = [{seed for _, seed in c.validation_cases()} for c in (tuned, confirmation)]
    assert seeds[0].isdisjoint(seeds[1]) and all(all(500 <= seed <= 599 for seed in group) for group in seeds)
    for (scenario, seed), (independent_scenario, independent_seed) in zip(
        tuned.validation_cases(), confirmation.validation_cases(), strict=True
    ):
        assert scenario == independent_scenario
        assert validation_overrides(tuned, scenario, seed) == validation_overrides(confirmation, scenario, independent_seed)
    assert validation_overrides(tuned, "public_transport_heavy", 517)["passengers"].bus == 60
    assert validation_overrides(tuned, "public_transport_heavy", 522)["passengers"].bus == 25
    assert tuned.episode_case(0)[1] != tuned.episode_case(1000)[1]
    assert all(1000 <= tuned.episode_case(i)[1] <= 1999 for i in range(2500))


def test_screen_is_symmetric_and_guardrails_precede_primary_score():
    configs = configurations()
    for name in RECIPES:
        assert configs["standard_dqn", name] == configs["human_centric_dqn", name]
    baseline = {"crossed_vehicles": 100, "p95_s": 40, "max_s": 100, "ambulance_s": 4}
    good = baseline | {"person_s": 15, "demand_person_s": 20, "green_switches": 10}
    bad = good | {"person_s": 5, "max_s": 150}
    assert order(good | rank(good, baseline, "human_centric_dqn")) < order(
        bad | rank(bad, baseline, "human_centric_dqn")
    )
    rows = [
        {"controller": controller, "recipe": recipe, "violations": 0, "excess": 0,
         "p95_s": 30, "green_switches": 8, "score": 10 if recipe == "steady" else index + 20}
        for controller in ("standard_dqn", "human_centric_dqn") for index, recipe in enumerate(RECIPES)
    ]
    assert shared_recipe(rows) == "steady"


def test_fast_headless_start_and_v2_live_controller_match_training(tmp_path):
    case = get_scenario("public_transport_heavy").with_overrides(seed=581, duration_s=60)
    actions = [2, 2, 0, 1, 1, 0, 2, 2, 0, 1, 1, 0]
    profile = "human_centric_v2"
    config = EnvConfig(
        scenario_id=case.scenario_id, duration_s=60, observation_profile=profile, output_dir=tmp_path,
    )
    traces = []
    for retry in (None, 0.025):
        with TrafficSignalEnv(replace(config, connect_retry_interval_s=retry)) as env:
            observation, metadata = env.reset(seed=581)
            observations, signals = [], []
            for action in actions:
                observations.append(observation.normalized)
                result = env.step(action)
                observation = result.observation
                signals.append(result.info.signal_after)
            traces.append((observations, signals, metadata["demand_fingerprint"]))
            train_report = env.get_metrics().to_dict()
    assert traces[0] == traces[1]

    class ScriptedPolicy:
        def __init__(self):
            self.trace = []

        def predict(self, observation):
            self.trace.append(observation)
            return actions[len(self.trace) - 1]

    policy = ScriptedPolicy()
    card = ModelCard("test", "DQN", profile, get_schema(profile).schema_id, ACTION_SPACE_ID, "x.zip", "test")
    with ControlledSession(build_settings(case, tmp_path, connect_retry_interval_s=0.025),
                           LearnedPolicyController(policy, card), planned=planned_demand(case)) as live:
        live.start()
        for _ in range(60):
            live.step()
        report = live.report().to_dict()
    assert policy.trace == traces[0][0]
    report["run"]["wall_clock_s"] = None
    assert report == train_report
