from dataclasses import replace
import unittest

from simulation.adapters.models import (
    ApproachState,
    ControlMode,
    IntersectionState,
    PhaseKind,
    SignalState,
    ThroughputState,
)
from simulation.controllers.density_based import DensityBasedConfig, DensityBasedController
from simulation.controllers.fixed_time import FixedTimeConfig, FixedTimeController
from simulation.controllers.registry import ControllerNotFoundError, create_controller


NS, EW = "north-south-green", "east-west-green"


def observation(phase=NS, elapsed=0.0, kind=PhaseKind.GREEN, vehicles=None, queues=None, passengers=None):
    """vehicles/queues/passengers map approach -> count (default 0)."""

    vehicles, queues, passengers = vehicles or {}, queues or {}, passengers or {}
    approaches = {
        name: ApproachState(
            approach=name,
            vehicle_count=vehicles.get(name, 0),
            passenger_count=passengers.get(name, vehicles.get(name, 0)),
            queue_vehicles=queues.get(name, 0),
            queue_length_m=0.0,
            max_waiting_time_s=0.0,
            waiting_person_seconds=0.0,
        )
        for name in ("north", "south", "east", "west")
    }
    signal = SignalState("center", ControlMode.MANAGED, kind, 0 if phase == NS else 3, phase, "", elapsed, None)
    return IntersectionState("center", approaches, 0.0, signal, False, [], [], ThroughputState(0, 0, 0, 0))


class FixedTimeTests(unittest.TestCase):
    def test_alternates_after_green_time_and_ignores_demand(self) -> None:
        controller = FixedTimeController()
        busy = {"east": 30}
        self.assertIsNone(controller.decide(observation(NS, 29, vehicles=busy, queues=busy), 29).phase)
        self.assertEqual(controller.decide(observation(NS, 30), 30).phase, EW)
        self.assertEqual(controller.decide(observation(EW, 30), 66).phase, NS)
        self.assertIsNone(controller.decide(observation(NS, 31, kind=PhaseKind.YELLOW), 31).phase)

    def test_green_times_are_configurable(self) -> None:
        controller = FixedTimeController(FixedTimeConfig((20, 40)))
        self.assertEqual(controller.decide(observation(NS, 20), 20).phase, EW)
        self.assertIsNone(controller.decide(observation(EW, 30), 56).phase)
        with self.assertRaises(ValueError):
            FixedTimeConfig((3,))
        with self.assertRaises(ValueError):
            FixedTimeController(FixedTimeConfig((20, 30, 40)))


class DensityBasedTests(unittest.TestCase):
    def decide(self, obs, now=20.0, config=None):
        return DensityBasedController(config).decide(obs, now)

    def test_switches_to_clearly_denser_group_after_min_green(self) -> None:
        heavy_ew = {"east": 6, "west": 4}
        self.assertIsNone(self.decide(observation(NS, 5, vehicles=heavy_ew, queues=heavy_ew)).phase)
        decision = self.decide(observation(NS, 15, vehicles={"north": 1, **heavy_ew}, queues={"north": 1, **heavy_ew}))
        self.assertEqual(decision.phase, EW)

    def test_hysteresis_and_ties_keep_active_group(self) -> None:
        # score NS = 3, EW = 4: below the 2.0 switch margin.
        obs = observation(NS, 20, vehicles={"north": 3, "east": 4}, queues={"north": 3, "east": 4})
        self.assertIsNone(self.decide(obs).phase)
        tie = observation(NS, 20, vehicles={"north": 5, "east": 5}, queues={"north": 5, "east": 5})
        self.assertIsNone(self.decide(tie).phase)

    def test_ignores_passenger_counts(self) -> None:
        obs = observation(
            NS, 20,
            vehicles={"north": 6, "east": 2}, queues={"north": 6, "east": 2},
            passengers={"north": 6, "east": 80},
        )
        self.assertIsNone(self.decide(obs).phase)

    def test_max_green_and_empty_active_group(self) -> None:
        busy_ns = {"north": 20, "south": 20}
        obs = observation(NS, 60, vehicles={**busy_ns, "east": 1}, queues={**busy_ns, "east": 1})
        self.assertEqual(self.decide(obs).phase, EW)
        # Max green without competing vehicles: no pointless switch.
        self.assertIsNone(self.decide(observation(NS, 60, vehicles=busy_ns, queues=busy_ns)).phase)
        empty = observation(NS, 12, vehicles={"west": 1})
        self.assertEqual(self.decide(empty).phase, EW)

    def test_max_red_prevents_starvation(self) -> None:
        config = DensityBasedConfig(max_green_s=300, max_red_s=60)
        busy_ns = {"north": 20, "south": 20}
        obs = observation(NS, 70, vehicles={**busy_ns, "west": 1}, queues={**busy_ns, "west": 1})
        decision = self.decide(obs, now=70, config=config)
        self.assertEqual(decision.phase, EW)
        self.assertIn("max red", decision.reason)

    def test_decision_interval(self) -> None:
        controller = DensityBasedController()
        heavy_ew = {"east": 10}
        controller.decide(observation(NS, 20), 20)
        obs = observation(NS, 22, vehicles={"north": 1, **heavy_ew}, queues={"north": 1, **heavy_ew})
        self.assertIsNone(controller.decide(obs, 22).phase)
        self.assertEqual(controller.decide(replace(obs, signal=replace(obs.signal, elapsed_s=25)), 25).phase, EW)

    def test_invalid_config(self) -> None:
        for kwargs in ({"min_green_s": 2}, {"max_green_s": 8}, {"decision_interval_s": 0}, {"queue_weight": -1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                DensityBasedConfig(**kwargs)


class RegistryTests(unittest.TestCase):
    def test_create_by_id_with_string_params(self) -> None:
        self.assertEqual(create_controller("fixed_time", {"green_s": "25,35"}).green_s, (25.0, 35.0))
        self.assertEqual(create_controller("density_based", {"max_green_s": "45"}).config.max_green_s, 45.0)
        with self.assertRaises(ControllerNotFoundError):
            create_controller("dqn")
        with self.assertRaises(ValueError):
            create_controller("density_based", {"unknown": "1"})


class SumoControllerTests(unittest.TestCase):
    def test_fixed_time_matches_b02_program(self) -> None:
        from simulation.controllers.runner import run_controlled
        from simulation.scenarios import build_settings, get_scenario

        settings = build_settings(get_scenario("balanced_traffic").with_overrides(duration_s=150))
        program = run_controlled(settings, 150).to_dict()
        fixed = run_controlled(settings, 150, FixedTimeController()).to_dict()
        for key in ("controller", "controller_parameters", "request_statuses"):
            program.pop(key), fixed.pop(key)
        for result in (program, fixed):
            result["report"]["run"].pop("wall_clock_s")  # machine timing, not behaviour
        self.assertEqual(program, fixed)

    def test_density_based_respects_safety_sequence(self) -> None:
        from simulation.adapters import SumoSimulation
        from simulation.scenarios import build_settings, get_scenario

        controller = DensityBasedController()
        settings = build_settings(get_scenario("unbalanced_traffic").with_overrides(duration_s=200))
        stages: list[list] = []  # [kind, phase, seconds]
        with SumoSimulation(settings) as sim:
            snapshot = sim.start()
            sim.signals.take_control(snapshot.time_s)
            while snapshot.time_s < 200:
                decision = controller.decide(snapshot.intersection, snapshot.time_s)
                if decision.phase:
                    self.assertTrue(sim.request_phase(decision.phase).accepted)
                snapshot = sim.step()
                signal = snapshot.intersection.signal
                key = [signal.kind, signal.phase_name]
                if stages and stages[-1][:2] == key:
                    stages[-1][2] += 1
                else:
                    stages.append([*key, 1])

        kinds = [kind for kind, _, _ in stages]
        self.assertGreater(kinds.count(PhaseKind.GREEN), 2)
        for (kind, _, seconds), (following, _, _) in zip(stages, stages[1:]):
            expected = {PhaseKind.GREEN: PhaseKind.YELLOW, PhaseKind.YELLOW: PhaseKind.ALL_RED,
                        PhaseKind.ALL_RED: PhaseKind.GREEN}[kind]
            self.assertEqual(following, expected)
            minimum = {PhaseKind.GREEN: 10, PhaseKind.YELLOW: 4, PhaseKind.ALL_RED: 2}[kind]
            self.assertGreaterEqual(seconds, minimum)


if __name__ == "__main__":
    unittest.main()
