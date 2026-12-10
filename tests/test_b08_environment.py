import math
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from simulation.adapters.models import PhaseKind
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.learned import (
    LearnedPolicyController,
    ModelCard,
    ModelCompatibilityError,
    ModelLoaderUnavailableError,
    ModelNotFoundError,
    UnavailableLoader,
)
from simulation.controllers.registry import (
    ControllerUnavailableError,
    controller_ids,
    create_controller,
    describe_controllers,
)
from simulation.environment import (
    ACTION_SPACE_ID,
    HUMAN_CENTRIC_V1,
    STANDARD_V1,
    Action,
    EnvConfig,
    InvalidActionError,
    TrafficSignalEnv,
)
from simulation.scenarios import AmbulanceEvent

AMBULANCE_NORTH_40 = {"ambulances": (AmbulanceEvent("north", 40.0),)}


def env(**kwargs) -> TrafficSignalEnv:
    kwargs.setdefault("scenario_id", "balanced_traffic")
    kwargs.setdefault("duration_s", 60)
    return TrafficSignalEnv(EnvConfig(**kwargs))


def run_episode(environment, actions, seed=42):
    observation, _ = environment.reset(seed=seed)
    results = []
    for action in actions:
        result = environment.step(action)
        results.append(result)
        if result.terminated or result.truncated:
            break
    return observation, results


class ObservationSchemaTests(unittest.TestCase):
    def test_fixed_order_size_and_profiles(self) -> None:
        self.assertEqual((STANDARD_V1.size, HUMAN_CENTRIC_V1.size), (36, 44))
        # The human profile extends the shared base without reordering it.
        self.assertEqual(HUMAN_CENTRIC_V1.names[:36], STANDARD_V1.names)
        self.assertEqual(STANDARD_V1.names[:4], ("north.vehicle_count", "south.vehicle_count",
                                                 "east.vehicle_count", "west.vehicle_count"))
        self.assertFalse([n for n in STANDARD_V1.names if "passenger" in n or "person" in n])
        self.assertTrue(all("passenger" in n or "person" in n for n in HUMAN_CENTRIC_V1.names[36:]))
        self.assertEqual(STANDARD_V1.schema_id, STANDARD_V1.schema_id)
        self.assertNotEqual(STANDARD_V1.schema_id, HUMAN_CENTRIC_V1.schema_id)

    def test_observation_values_match_schema(self) -> None:
        with env(observation_profile="human_centric_v1") as human, env() as standard:
            _, human_results = run_episode(human, [Action.KEEP] * 4)
            _, standard_results = run_episode(standard, [Action.KEEP] * 4)
        h, s = human_results[-1].observation, standard_results[-1].observation
        self.assertEqual((len(h.values), len(s.values)), (44, 36))
        self.assertEqual(h.values[:36], s.values)
        self.assertTrue(all(math.isfinite(v) for v in h.values))
        self.assertTrue(all(0.0 <= v <= 1.0 for v in h.normalized))
        self.assertEqual(h.schema_id, HUMAN_CENTRIC_V1.schema_id)


class LifecycleTests(unittest.TestCase):
    def test_reset_clears_all_state(self) -> None:
        with env(scenario_id="ambulance_emergency", duration_s=60, scenario_overrides=AMBULANCE_NORTH_40,
                 ambulance_priority=EmergencyPriorityConfig()) as environment:
            run_episode(environment, [Action.EAST_WEST_GREEN] * 12)
            self.assertGreater(environment.get_metrics().waiting.total_vehicle_waiting_s, 0)
            self.assertEqual(environment.get_metrics().emergency.ambulances_seen, 1)
            observation, info = environment.reset(seed=42)
            metrics = environment.get_metrics()
            self.assertEqual((observation.time_s, metrics.run.steps), (0.0, 0))
            self.assertEqual(metrics.waiting.total_vehicle_waiting_s, 0.0)
            self.assertEqual(metrics.emergency.ambulances_seen, 0)
            self.assertFalse(environment.done)
            self.assertEqual(info["traffic_seed"], 42)

    def test_time_limit_truncates_and_step_after_end_fails(self) -> None:
        with env(duration_s=12) as environment:
            _, results = run_episode(environment, [Action.KEEP] * 5)
            self.assertEqual([r.truncated for r in results], [False, False, True])
            self.assertEqual(results[-1].info.time_s, 12.0)
            self.assertFalse(results[-1].terminated)
            with self.assertRaises(RuntimeError):
                environment.step(Action.KEEP)

    def test_determinism_and_independent_environments(self) -> None:
        actions = [2, 2, 0, 1, 1, 0, 2, 0, 1, 2, 0, 0]
        first, second = env(), env()
        try:
            first.reset(seed=7), second.reset(seed=7)
            for action in actions:  # interleaved: two SUMO processes at once
                a, b = first.step(action), second.step(action)
                self.assertEqual(a.observation.values, b.observation.values)
                self.assertEqual(a.signals, b.signals)
            self.assertEqual(first.get_metrics().waiting, second.get_metrics().waiting)
        finally:
            first.close(), second.close()


class ActionTests(unittest.TestCase):
    def test_invalid_actions(self) -> None:
        with env() as environment:
            environment.reset()
            for action in (3, -1, True, "1", 1.5, None):
                with self.subTest(action=action), self.assertRaises(InvalidActionError):
                    environment.step(action)
        with env(invalid_action="keep") as environment:
            environment.reset()
            info = environment.step(7).info
            self.assertEqual((info.action_valid, info.applied_action, info.requested_action), (False, 0, 7))

    def test_actions_cannot_bypass_safety(self) -> None:
        stages: list[list] = []
        with env(duration_s=60, decision_interval_s=1) as environment:
            environment.reset()
            for step in range(60):
                result = environment.step(Action.EAST_WEST_GREEN if step % 2 else Action.NORTH_SOUTH_GREEN)
                kind = result.info.signal_after["kind"]
                if stages and stages[-1][0] == kind:
                    stages[-1][1] += 1
                else:
                    stages.append([kind, 1])
                if result.truncated:
                    break
        self.assertGreater(len(stages), 3)
        order = {"green": "yellow", "yellow": "all_red", "all_red": "green"}
        minimum = {"green": 10, "yellow": 4, "all_red": 2}
        for (kind, seconds), (following, _) in zip(stages, stages[1:]):
            self.assertEqual(following, order[kind])
            self.assertGreaterEqual(seconds, minimum[kind])

    def test_requested_vs_applied_and_queued_request(self) -> None:
        with env() as environment:
            environment.reset()
            info = environment.step(Action.EAST_WEST_GREEN).info  # t=0, min green not reached
            self.assertEqual((info.applied_action_name, info.request_status), ("east_west_green", "queued"))
            self.assertEqual(info.signal_after["kind"], "green")


class AmbulancePriorityTests(unittest.TestCase):
    def test_priority_overrides_agent_and_is_reported(self) -> None:
        waits = {}
        for enabled in (False, True):
            with env(scenario_id="ambulance_emergency", duration_s=100, scenario_overrides=AMBULANCE_NORTH_40,
                     ambulance_priority=EmergencyPriorityConfig() if enabled else None) as environment:
                _, results = run_episode(environment, [Action.EAST_WEST_GREEN] * 20)
                waits[enabled] = environment.get_metrics().emergency.total_ambulance_waiting_s
                overridden = [r.info for r in results if r.info.emergency_override_at_decision]
        self.assertLess(waits[True], waits[False])
        self.assertTrue(overridden)
        self.assertTrue(all(i.applied_action == Action.NORTH_SOUTH_GREEN for i in overridden))
        self.assertTrue(all(i.requested_action == Action.EAST_WEST_GREEN for i in overridden))


class RewardSignalTests(unittest.TestCase):
    def test_interval_deltas_sum_to_episode_metrics(self) -> None:
        with env(scenario_id="unbalanced_traffic", duration_s=120) as environment:
            _, results = run_episode(environment, [1, 1, 2, 2, 0, 2, 1] * 4)
            report = environment.get_metrics()
        total = lambda field: sum(getattr(r.signals, field) for r in results)
        self.assertAlmostEqual(total("vehicle_waiting_delta_s"), report.waiting.total_vehicle_waiting_s, places=3)
        self.assertAlmostEqual(total("person_waiting_delta_s"), report.waiting.total_person_waiting_s, places=3)
        self.assertEqual(total("crossed_vehicles_delta"), report.throughput.crossed_vehicles)
        self.assertEqual(total("crossed_passengers_delta"), report.throughput.crossed_passengers)
        self.assertEqual(total("completed_vehicles_delta"), report.throughput.completed_vehicles)
        self.assertAlmostEqual(total("blocked_vehicle_seconds_delta"), report.demand.blocked_vehicle_seconds, places=3)
        self.assertEqual(sum(r.signals.green_switches for r in results),
                         sum(r.signals.phase_changed for r in results))


class RegistryAndContractTests(unittest.TestCase):
    def test_dqn_modes_are_listed_but_unavailable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch(
            "reinforcement_learning.agents.inference.MODELS_ROOT", Path(tmp) / "missing"
        ):
            self._assert_missing_package_catalog()

    def _assert_missing_package_catalog(self) -> None:
        described = {d["controller_id"]: d for d in describe_controllers()}
        self.assertEqual(set(described), {"fixed_time", "density_based", "standard_dqn", "human_centric_dqn"})
        self.assertFalse(described["standard_dqn"]["available"])
        self.assertIn("model_dir", described["human_centric_dqn"]["parameters"])
        self.assertEqual(controller_ids(), ("fixed_time", "density_based"))
        for cid in ("standard_dqn", "human_centric_dqn"):
            with self.subTest(cid=cid), self.assertRaises(ControllerUnavailableError):
                create_controller(cid)

    def test_unavailable_dqn_is_recorded_as_failed_experiment(self) -> None:
        from experiments.execution import FAILED, build_record, execute
        from experiments.spec import ExperimentSpec

        def in_process(spec):
            try:
                return "success", execute(spec)
            except Exception as exc:
                return FAILED, {"type": type(exc).__name__, "message": str(exc), "traceback": None}

        with tempfile.TemporaryDirectory() as tmp, patch(
            "reinforcement_learning.agents.inference.MODELS_ROOT", Path(tmp) / "missing"
        ):
            record = build_record(ExperimentSpec("balanced_traffic", "standard_dqn", 610, 60), "g", {}, in_process)
        self.assertEqual((record["status"], record["error"]["type"]), (FAILED, "ControllerUnavailableError"))
        self.assertIsNone(record["metrics"])

    def test_model_card_validation(self) -> None:
        card = ModelCard("standard_dqn", "dqn", "standard_v1", STANDARD_V1.schema_id, ACTION_SPACE_ID,
                         "model.pt", "pytorch")
        self.assertIs(card.validate("standard_v1"), STANDARD_V1)
        with self.assertRaises(ModelCompatibilityError):
            card.validate("human_centric_v1")
        with self.assertRaises(ModelCompatibilityError):
            ModelCard(**{**card.__dict__, "observation_schema_id": "standard_v1:old"}).validate()
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ModelNotFoundError):
                LearnedPolicyController.from_directory(tmp, UnavailableLoader())
            card.save(Path(tmp))
            with self.assertRaises(ModelNotFoundError):  # card present, model file missing
                LearnedPolicyController.from_directory(tmp, UnavailableLoader())
            (Path(tmp) / "model.pt").write_bytes(b"")
            with self.assertRaises(ModelLoaderUnavailableError):
                LearnedPolicyController.from_directory(tmp, UnavailableLoader())

    def test_learned_controller_matches_environment_on_same_actions(self) -> None:
        """A test-only scripted policy (not a model) run through the
        experiment runner gives the same metrics as the environment."""
        from simulation.controllers.runner import run_controlled
        from simulation.scenarios import build_settings, get_scenario, planned_demand

        actions = [2, 2, 0, 1, 1, 0, 2, 2, 1, 0, 2, 1]

        class ScriptedPolicy:
            def __init__(self):
                self.queue = list(actions)

            def predict(self, observation):
                return self.queue.pop(0) if self.queue else 0

        card = ModelCard("test", "scripted", "standard_v1", STANDARD_V1.schema_id, ACTION_SPACE_ID, "-", "none")
        scenario = get_scenario("balanced_traffic").with_overrides(duration_s=60, seed=42)
        run = run_controlled(build_settings(scenario), 60, LearnedPolicyController(ScriptedPolicy(), card),
                             planned=planned_demand(scenario))
        with env() as environment:
            run_episode(environment, actions)
            report = environment.get_metrics().to_dict()
        report["run"].pop("wall_clock_s"), run.report["run"].pop("wall_clock_s")
        self.assertEqual(report, run.report)

    def test_classical_controllers_still_run(self) -> None:
        from simulation.controllers.runner import run_controlled
        from simulation.scenarios import build_settings, get_scenario

        settings = build_settings(get_scenario("balanced_traffic").with_overrides(duration_s=60))
        for cid in ("fixed_time", "density_based"):
            with self.subTest(cid=cid):
                self.assertEqual(run_controlled(settings, 60, create_controller(cid)).steps, 60)


if __name__ == "__main__":
    unittest.main()
