from pathlib import Path
import json
import unittest

from simulation.adapters.layout import BASIC_INTERSECTION
from simulation.adapters.models import ControlMode, PhaseKind
from simulation.adapters.observers import ThroughputTracker
from simulation.controllers.safety import (
    ConflictMatrix,
    SafetyTimings,
    SignalPhase,
    SignalSafetyValidator,
    UnsafeSignalStateError,
)
from simulation.controllers.signal_controller import RequestStatus, SafeSignalController


ROOT = Path(__file__).resolve().parents[1]
NET = ROOT / "simulation" / "networks" / "basic_intersection.net.xml"
PROGRAM = [
    SignalPhase(0, "north-south-green", "gggrrrgggrrr", 30),
    SignalPhase(1, "north-south-yellow", "yyyrrryyyrrr", 4),
    SignalPhase(2, "all-red-1", "rrrrrrrrrrrr", 2),
    SignalPhase(3, "east-west-green", "rrrgggrrrggg", 30),
    SignalPhase(4, "east-west-yellow", "rrryyyrrryyy", 4),
    SignalPhase(5, "all-red-2", "rrrrrrrrrrrr", 2),
]


class FakeBackend:
    def __init__(self, phase_index: int = 0, spent: float = 0.0) -> None:
        self.phase_index, self.spent = phase_index, spent
        self.applied: list[str] = []

    def program_phases(self):
        return PROGRAM

    def current_program_phase(self):
        return self.phase_index, self.spent

    def apply_state(self, state: str) -> None:
        self.applied.append(state)


class SafetyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.conflicts = ConflictMatrix.from_net_file(NET, "center")
        self.validator = SignalSafetyValidator(self.conflicts)

    def test_program_phases_are_safe(self) -> None:
        self.assertEqual(self.conflicts.link_count, 12)
        for phase in PROGRAM:
            self.validator.validate(phase.state)

    def test_conflicting_greens_are_rejected(self) -> None:
        for state in ("gggggggggggg", "GGGrrrGGGrrr", "gggyyyrrrrrr"):
            with self.subTest(state=state), self.assertRaises(UnsafeSignalStateError):
                self.validator.validate(state)

    def test_timings_enforce_safety_floor(self) -> None:
        with self.assertRaises(ValueError):
            SafetyTimings(yellow_s=1)
        with self.assertRaises(ValueError):
            SafetyTimings(all_red_s=0)


class SignalControllerTests(unittest.TestCase):
    def make(self, **backend_kwargs) -> tuple[SafeSignalController, FakeBackend]:
        backend = FakeBackend(**backend_kwargs)
        conflicts = ConflictMatrix.from_net_file(NET, "center")
        return SafeSignalController(backend, conflicts, "center", SafetyTimings(10, 4, 2)), backend

    def test_request_waits_for_min_green_then_yellow_all_red_green(self) -> None:
        controller, backend = self.make(phase_index=0, spent=3.0)
        result = controller.request_phase("east-west-green", now=3.0)
        self.assertEqual(result.status, RequestStatus.QUEUED)
        self.assertEqual(result.earliest_switch_time_s, 10.0)
        self.assertIs(controller.mode, ControlMode.MANAGED)

        kinds = {}
        for now in range(4, 20):
            controller.update(float(now))
            kinds[now] = controller.current(float(now)).kind
        self.assertEqual(kinds[9], PhaseKind.GREEN)
        self.assertEqual(kinds[10], PhaseKind.YELLOW)
        self.assertEqual(kinds[14], PhaseKind.ALL_RED)
        self.assertEqual(kinds[16], PhaseKind.GREEN)
        self.assertEqual(
            backend.applied,
            ["gggrrrgggrrr", "yyyrrryyyrrr", "rrrrrrrrrrrr", "rrrgggrrrggg"],
        )

    def test_invalid_and_duplicate_requests(self) -> None:
        controller, _ = self.make()
        self.assertEqual(controller.request_phase("all-red-1", 0).status, RequestStatus.REJECTED)
        self.assertEqual(controller.request_phase(99, 0).status, RequestStatus.REJECTED)
        self.assertIs(controller.mode, ControlMode.SUMO_PROGRAM)
        self.assertEqual(controller.request_phase(0, 0).status, RequestStatus.ALREADY_ACTIVE)

    def test_takeover_during_yellow_finishes_clearance(self) -> None:
        controller, backend = self.make(phase_index=1, spent=1.0)
        result = controller.request_phase("north-south-green", now=50.0)
        self.assertEqual(result.status, RequestStatus.REDIRECTED)
        for now in range(51, 56):
            controller.update(float(now))
        state = controller.current(55.0)
        self.assertEqual((state.kind, state.phase_index), (PhaseKind.GREEN, 0))
        self.assertEqual(backend.applied[1], "rrrrrrrrrrrr")


class ThroughputTests(unittest.TestCase):
    def test_counts_vehicle_once_after_crossing(self) -> None:
        tracker = ThroughputTracker(BASIC_INTERSECTION)
        tracker.update({"bus": "north_in"}, {"bus": 40})
        tracker.update({"bus": ":center_2"}, {"bus": 40})
        tracker.update({"bus": "east_out"}, {"bus": 40})
        tracker.update({"bus": "east_out"}, {"bus": 40})
        state = tracker.state()
        self.assertEqual((state.vehicles_total, state.passengers_total), (1, 40))
        self.assertEqual(state.passengers_by_approach["north"], 40)
        self.assertEqual(state.vehicles_last_step, 0)


class SumoIntegrationTests(unittest.TestCase):
    def test_lifecycle_snapshot_and_reset(self) -> None:
        from simulation.adapters import SimulationNotRunningError, SimulationSettings, SumoSimulation

        sim = SumoSimulation(SimulationSettings(seed=42))
        try:
            sim.start()
            snapshot = sim.step(30)
            self.assertEqual(snapshot.time_s, 30.0)
            self.assertGreater(snapshot.departed_vehicles, 0)
            self.assertEqual(set(snapshot.intersection.approaches), {"north", "south", "east", "west"})
            json.loads(snapshot.to_json())

            self.assertTrue(sim.request_phase("east-west-green").accepted)
            sim.step(10)
            self.assertEqual(sim.get_state().intersection.signal.phase_name, "east-west-green")

            snapshot = sim.reset(seed=7)
            self.assertEqual((snapshot.time_s, snapshot.seed), (0.0, 7))
            self.assertIs(snapshot.intersection.signal.mode, ControlMode.SUMO_PROGRAM)
        finally:
            sim.close()
            sim.close()
        with self.assertRaises(SimulationNotRunningError):
            sim.get_state()


if __name__ == "__main__":
    unittest.main()
