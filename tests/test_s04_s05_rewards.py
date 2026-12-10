from dataclasses import replace

import pytest

from reinforcement_learning.rewards import HumanCentricReward, StandardReward
from simulation.environment import EnvConfig
from simulation.environment.signals import reward_signals
from simulation.metrics import MetricsCollector, MetricsConfig, PlannedVehicle
from tests.test_b07_metrics import snapshot, vehicle


def interval(collector, *states):
    start = collector.totals()
    for state in states:
        collector.observe(state, 1.0)
    return reward_signals(
        start, collector.totals(), (0, 0), states[-1],
        green_switches=0, emergency_vehicle=None, emergency_override=False,
        waiting_threshold_s=collector.config.waiting_threshold_s,
    )


def test_no_traffic_or_unknown_unscheduled_demand_costs_zero():
    signals = interval(MetricsCollector(("north",)), snapshot(1, []))
    assert StandardReward()(signals).reward == 0
    assert HumanCentricReward()(signals).reward == 0


def test_car_and_bus_count_equally_for_standard_but_not_for_human():
    car = vehicle("car", 0, passengers=1)
    bus = replace(vehicle("bus", 0, passengers=40), vehicle_type="bus")
    standard, human = StandardReward(), HumanCentricReward()
    car_signals = interval(MetricsCollector(("north",)), snapshot(1, [car]))
    bus_signals = interval(MetricsCollector(("north",)), snapshot(1, [bus]))
    both_signals = interval(MetricsCollector(("north",)), snapshot(1, [car, bus]))
    assert standard(car_signals).reward == standard(bus_signals).reward == -0.01
    assert standard(both_signals).reward == -0.02
    assert human(car_signals).reward == -0.002
    assert human(bus_signals).reward == -0.08
    assert human(both_signals).reward == -0.082


def test_repeated_intervals_charge_only_new_wait_and_leave_moving_vehicles_uncharged():
    collector = MetricsCollector(("north",), MetricsConfig(90))
    stopped = replace(vehicle("bus", 0, passengers=40), waiting_time_s=150)
    first = interval(collector, snapshot(1, [stopped]), snapshot(2, [stopped]))
    next_step = interval(collector, snapshot(3, [stopped]))
    moving = interval(collector, snapshot(4, [replace(stopped, speed_mps=10)]))
    assert [StandardReward()(s).raw_cost for s in (first, next_step, moving)] == [2, 1, 0]
    assert [HumanCentricReward()(s).raw_cost for s in (first, next_step, moving)] == [80, 40, 0]
    assert moving.max_active_vehicle_waiting_s == 3


def test_pending_demand_is_charged_once_per_second_even_when_vehicle_is_later_inserted():
    collector = MetricsCollector(("north",), planned=[PlannedVehicle("bus", 0, 40), PlannedVehicle("car", 0, 1)])
    pending = interval(collector, snapshot(1, [], pending=("bus", "car")), snapshot(2, [], pending=("bus",)))
    inserted = interval(collector, snapshot(3, [vehicle("bus", 10, passengers=40, delay=2)]))
    assert StandardReward()(pending).blocked_waiting_cost == 3
    assert HumanCentricReward()(pending).blocked_waiting_cost == 81
    assert pending.inserted_depart_delay_delta_s == 0 and inserted.inserted_depart_delay_delta_s == 2
    assert StandardReward()(inserted).reward == HumanCentricReward()(inserted).reward == 0


@pytest.mark.parametrize("planned", [None, []])
def test_unknown_blocked_passengers_fail_explicitly(planned):
    signals = interval(MetricsCollector(("north",), planned=planned), snapshot(1, [], pending=("unknown",)))
    assert StandardReward()(signals).raw_cost == 1
    with pytest.raises(ValueError, match="blocked passenger waiting is unknown"):
        HumanCentricReward()(signals)


def test_soft_fairness_threshold_and_magnitude_are_integrated_only_while_waiting():
    collector = MetricsCollector(("north",), MetricsConfig(waiting_threshold_s=90))
    car = vehicle("car", 0)
    below = interval(collector, *(snapshot(t, [car]) for t in range(1, 90)))
    at = interval(collector, snapshot(90, [car]))
    above = interval(collector, snapshot(91, [car]), snapshot(92, [car]))
    moving = interval(collector, snapshot(93, [replace(car, speed_mps=8)]))
    assert [s.excess_waiting_integral_delta_s2 for s in (below, at, above, moving)] == [0, 0, 3, 0]
    weighted = HumanCentricReward(scale=10, fairness_weight=3)(above)
    assert weighted.fairness_penalty == pytest.approx(0.1)
    assert weighted.raw_cost == pytest.approx(2.1)
    assert weighted.reward == pytest.approx(-0.21)
    assert HumanCentricReward(fairness_weight=0)(above).raw_cost == 2
    assert StandardReward()(above).raw_cost == 2


@pytest.mark.parametrize("value", [-1, float("nan"), float("inf"), True])
def test_invalid_reward_configuration_and_counter_values_are_rejected(value):
    for create in (lambda: StandardReward(value), lambda: HumanCentricReward(scale=value),
                   lambda: HumanCentricReward(fairness_weight=value), lambda: MetricsConfig(value)):
        with pytest.raises(ValueError):
            create()
    signals = interval(MetricsCollector(("north",)), snapshot(1, []))
    with pytest.raises(ValueError):
        StandardReward()(replace(signals, vehicle_waiting_delta_s=value))
    with pytest.raises(ValueError):
        HumanCentricReward()(replace(signals, person_waiting_delta_s=value))


def test_zero_scale_and_overflow_are_explicit_errors():
    with pytest.raises(ValueError, match="scale"):
        StandardReward(scale=0)
    with pytest.raises(ValueError, match="scale"):
        HumanCentricReward(scale=0)
    signals = interval(MetricsCollector(("north",)), snapshot(1, []))
    with pytest.raises(ValueError, match="finite"):
        StandardReward()(replace(signals, vehicle_waiting_delta_s=1e308, blocked_vehicle_seconds_delta=1e308))
    with pytest.raises(ValueError, match="finite"):
        HumanCentricReward(scale=1e-300)(replace(signals, person_waiting_delta_s=1e100))


@pytest.mark.parametrize(("scenario", "density"), [("public_transport_heavy", 1), ("unbalanced_traffic", 3)])
def test_headless_rewards_match_measured_sumo_counters(scenario, density, tmp_path):
    pytest.importorskip("gymnasium")
    from reinforcement_learning.environments.gym_env import TrafficMindGymEnv

    streams = {}
    for objective in (StandardReward(), HumanCentricReward()):
        config = EnvConfig(
            scenario_id=scenario, observation_profile=objective.observation_profile, duration_s=240,
            scenario_overrides={"density": density}, output_dir=tmp_path,
        )
        results = []
        with TrafficMindGymEnv(config, reward_fn=objective) as env:
            _, reset_info = env.reset(seed=42)
            while True:
                _, reward, terminated, truncated, info = env.step(0)
                signals, costs = info["reward_signals"], info["reward_components"]
                human = isinstance(objective, HumanCentricReward)
                waiting = signals["person_waiting_delta_s" if human else "vehicle_waiting_delta_s"]
                blocked = signals["blocked_person_seconds_delta" if human else "blocked_vehicle_seconds_delta"]
                excess = signals["excess_waiting_integral_delta_s2"] / 90 if human else 0
                assert costs["network_waiting_cost"] == waiting and costs["blocked_waiting_cost"] == blocked
                assert costs["fairness_penalty"] == pytest.approx(excess)
                assert reward == pytest.approx(-(waiting + blocked + excess) / objective.scale)
                results.append((signals, costs))
                if terminated or truncated:
                    report = info["metrics"]
                    break

        def total(key):
            return sum(signals[key] for signals, _ in results)

        assert total("vehicle_waiting_delta_s") == pytest.approx(report["waiting"]["total_vehicle_waiting_s"])
        assert total("person_waiting_delta_s") == pytest.approx(report["waiting"]["total_person_waiting_s"])
        assert total("blocked_vehicle_seconds_delta") == pytest.approx(report["demand"]["blocked_vehicle_seconds"])
        assert total("person_waiting_delta_s") > total("vehicle_waiting_delta_s") > 0
        assert total("excess_waiting_integral_delta_s2") > 0
        if density > 1:
            assert total("blocked_person_seconds_delta") >= total("blocked_vehicle_seconds_delta") > 0
        streams[objective.observation_profile] = (reset_info["demand_fingerprint"], [s for s, _ in results])
        print(
            f"{scenario} {objective.observation_profile}: vehicle_s={total('vehicle_waiting_delta_s')}, "
            f"person_s={total('person_waiting_delta_s')}, blocked_vehicle_s={total('blocked_vehicle_seconds_delta')}, "
            f"blocked_person_s={total('blocked_person_seconds_delta')}, excess_s2={total('excess_waiting_integral_delta_s2')}"
        )
    assert streams["standard_v1"] == streams["human_centric_v1"]


def test_reward_profile_must_match_gym_observation_profile():
    pytest.importorskip("gymnasium")
    from reinforcement_learning.environments.gym_env import TrafficMindGymEnv

    with pytest.raises(ValueError, match="human_centric_v1"):
        TrafficMindGymEnv(EnvConfig(observation_profile="standard_v1"), reward_fn=HumanCentricReward())
