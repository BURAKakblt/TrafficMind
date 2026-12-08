from pathlib import Path
import unittest

from simulation.adapters.models import (
    AmbulanceStage,
    AmbulanceState,
    ControlMode,
    IntersectionState,
    PhaseKind,
    SignalState,
    ThroughputState,
)
from simulation.controllers.base import ControlContext
from simulation.controllers.density_based import DensityBasedController
from simulation.controllers.emergency import (
    CrossingOutcome,
    EmergencyPriority,
    EmergencyPriorityConfig,
    PriorityAwareController,
    PriorityStatus,
)
from simulation.controllers.fixed_time import FixedTimeController
from simulation.controllers.safety import ConflictMatrix, SignalPhase


ROOT = Path(__file__).resolve().parents[1]
NS, EW = "north-south-green", "east-west-green"
PROGRAM = (
    SignalPhase(0, NS, "gggrrrgggrrr", 30),
    SignalPhase(1, "north-south-yellow", "yyyrrryyyrrr", 4),
    SignalPhase(2, "all-red-1", "rrrrrrrrrrrr", 2),
    SignalPhase(3, EW, "rrrgggrrrggg", 30),
    SignalPhase(4, "east-west-yellow", "rrryyyrrryyy", 4),
    SignalPhase(5, "all-red-2", "rrrrrrrrrrrr", 2),
)
CONTEXT = ControlContext(
    PROGRAM, ConflictMatrix.from_net_file(ROOT / "simulation" / "networks" / "basic_intersection.net.xml", "center").links
)


def ambulance(vid="amb", approach="west", distance=100.0, exit_="east", stage=AmbulanceStage.APPROACHING,
              speed=10.0, lane_position=0.0):
    road = {
        AmbulanceStage.APPROACHING: f"{approach}_in",
        AmbulanceStage.IN_JUNCTION: ":center_10",
        AmbulanceStage.EXITING: f"{exit_}_out",
    }[stage]
    on_approach = stage is AmbulanceStage.APPROACHING
    return AmbulanceState(
        vid, approach if on_approach else None, road, distance if on_approach else None, speed, 0.0,
        stage, exit_, None, lane_position,
    )


def observation(ambulances=(), phase=NS, elapsed=20.0, kind=PhaseKind.GREEN):
    signal = SignalState("center", ControlMode.MANAGED, kind, 0 if phase == NS else 3, phase, "", elapsed, None)
    return IntersectionState("center", {}, 0.0, signal, bool(ambulances), [], list(ambulances), ThroughputState(0, 0, 0, 0))


def layer(**config) -> EmergencyPriority:
    priority = EmergencyPriority(EmergencyPriorityConfig(**config))
    priority.attach(CONTEXT)
    return priority


class DetectionAndPhaseTests(unittest.TestCase):
    def test_detection_distance_and_phase_for_movement(self) -> None:
        priority = layer()
        self.assertFalse(priority.update(observation([ambulance(distance=180)]), 1).active)
        decision = priority.update(observation([ambulance(distance=140)]), 2)
        self.assertEqual((decision.phase, decision.vehicle_id), (EW, "amb"))
        record = priority.records["amb"]
        self.assertEqual((record.detected_s, record.priority_requested_s), (2, 2))
        self.assertFalse(record.protected_movement)  # all greens are permissive "g"

        north_left = layer().update(observation([ambulance(approach="north", exit_="east")]), 0)
        self.assertEqual(north_left.phase, NS)

    def test_unsupported_movement_gets_no_priority(self) -> None:
        priority = layer()
        # A U-turn has no signal link, so no phase can serve it.
        self.assertFalse(priority.update(observation([ambulance(approach="north", exit_="north")]), 0).active)
        self.assertIs(priority.records["amb"].status, PriorityStatus.UNSUPPORTED)


class LifecycleTests(unittest.TestCase):
    def test_holds_until_cleared_then_releases_without_retrigger(self) -> None:
        priority = layer(clearance_distance_m=10)
        self.assertEqual(priority.update(observation([ambulance()]), 0).phase, EW)
        self.assertEqual(priority.update(observation([ambulance(stage=AmbulanceStage.IN_JUNCTION)]), 3).phase, EW)
        self.assertEqual(
            priority.update(observation([ambulance(stage=AmbulanceStage.EXITING, lane_position=4)]), 4).phase, EW
        )
        cleared = priority.update(observation([ambulance(stage=AmbulanceStage.EXITING, lane_position=12)]), 5)
        self.assertFalse(cleared.active)
        record = priority.records["amb"]
        self.assertEqual((record.outcome, record.status), (CrossingOutcome.CLEARED, PriorityStatus.RELEASED))
        self.assertEqual((record.entered_junction_s, record.cleared_s, record.priority_active_s), (3, 5, 5))
        self.assertFalse(priority.update(observation([ambulance(stage=AmbulanceStage.EXITING, lane_position=40)]), 6).active)

    def test_vanished_ambulance_is_lost_and_released(self) -> None:
        priority = layer()
        priority.update(observation([ambulance()]), 0)
        self.assertFalse(priority.update(observation([]), 1).active)
        self.assertIs(priority.records["amb"].outcome, CrossingOutcome.LOST)

    def test_priority_times_out(self) -> None:
        priority = layer(max_priority_s=20)
        priority.update(observation([ambulance(speed=0)]), 0)
        self.assertTrue(priority.update(observation([ambulance(speed=0)]), 19).active)
        self.assertFalse(priority.update(observation([ambulance(speed=0)]), 20).active)
        record = priority.records["amb"]
        self.assertIs(record.status, PriorityStatus.TIMED_OUT)
        self.assertEqual(record.total_waiting_s, 20)

    def test_disabled_only_tracks(self) -> None:
        priority = layer(enabled=False)
        self.assertFalse(priority.update(observation([ambulance()], phase=EW), 0).active)
        record = priority.records["amb"]
        self.assertEqual((record.status, record.green_at_s), (PriorityStatus.DISABLED, 0))


class MultipleAmbulanceTests(unittest.TestCase):
    def test_nearest_first_and_sticky_until_cleared(self) -> None:
        priority = layer()
        far = ambulance("a-far", approach="west", distance=120)
        near = ambulance("b-near", approach="north", distance=40, exit_="south")
        self.assertEqual(priority.update(observation([far, near]), 0).vehicle_id, "b-near")
        # The far one gets closer but does not steal the priority.
        closer = ambulance("a-far", approach="west", distance=10)
        self.assertEqual(priority.update(observation([closer, near]), 1).vehicle_id, "b-near")
        self.assertEqual(priority.update(observation([closer]), 2).vehicle_id, "a-far")

    def test_policy_picks_next_ambulance_after_release(self) -> None:
        served = ambulance("c-served", distance=50)
        early = ambulance("a-early", approach="north", exit_="south", distance=140)
        late = ambulance("b-late", approach="south", exit_="north", distance=10)
        for policy, expected in (("nearest", "b-late"), ("first_detected", "a-early")):
            with self.subTest(policy=policy):
                priority = layer(policy=policy)
                priority.update(observation([served]), 0)
                priority.update(observation([served, early]), 1)
                priority.update(observation([served, early, late]), 2)
                # c-served leaves the network: the policy chooses the next one.
                self.assertEqual(priority.update(observation([early, late]), 3).vehicle_id, expected)

    def test_invalid_config(self) -> None:
        for kwargs in ({"detection_distance_m": 0}, {"max_priority_s": -1}, {"policy": "random"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                EmergencyPriorityConfig(**kwargs)


class WrapperTests(unittest.TestCase):
    def test_overrides_base_only_while_active(self) -> None:
        base = DensityBasedController()
        controller = PriorityAwareController(base, layer())
        controller.attach(CONTEXT)
        decision = controller.decide(observation([ambulance()], phase=NS, elapsed=3), 3)
        self.assertEqual(decision.phase, EW)
        self.assertEqual(base._last_green[0], 3)  # base timers kept current

        plain = PriorityAwareController(FixedTimeController(), layer())
        plain.attach(CONTEXT)
        self.assertEqual(plain.decide(observation(phase=NS, elapsed=30), 30).phase, EW)
        self.assertIsNone(plain.decide(observation(phase=NS, elapsed=12), 12).phase)


class SumoPriorityTests(unittest.TestCase):
    def test_priority_reduces_red_wait_and_keeps_safety_sequence(self) -> None:
        from simulation.adapters import SumoSimulation
        from simulation.controllers.runner import run_controlled
        from simulation.scenarios import AmbulanceEvent, build_settings, get_scenario

        scenario = get_scenario("ambulance_emergency").with_overrides(
            duration_s=100, ambulances=(AmbulanceEvent("north", 40.0),)
        )
        settings = build_settings(scenario)
        off = run_controlled(settings, 100, FixedTimeController())
        on = run_controlled(settings, 100, FixedTimeController(), emergency=EmergencyPriorityConfig())
        self.assertLess(on.emergency["total_ambulance_waiting_s"], off.emergency["total_ambulance_waiting_s"])
        self.assertEqual(on.emergency["ambulances"][0]["outcome"], "cleared")

        controller = PriorityAwareController(FixedTimeController(), EmergencyPriority())
        stages: list[list] = []
        with SumoSimulation(settings) as sim:
            snapshot = sim.start()
            sim.signals.take_control(snapshot.time_s)
            controller.attach(ControlContext.from_signals(sim.signals))
            while snapshot.time_s < 100:
                decision = controller.decide(snapshot.intersection, snapshot.time_s)
                if decision.phase:
                    sim.request_phase(decision.phase)
                snapshot = sim.step()
                signal = snapshot.intersection.signal
                if stages and stages[-1][0] == signal.kind:
                    stages[-1][1] += 1
                else:
                    stages.append([signal.kind, 1])
        for (kind, seconds), (following, _) in zip(stages, stages[1:]):
            expected = {PhaseKind.GREEN: PhaseKind.YELLOW, PhaseKind.YELLOW: PhaseKind.ALL_RED,
                        PhaseKind.ALL_RED: PhaseKind.GREEN}[kind]
            self.assertEqual(following, expected)
            self.assertGreaterEqual(seconds, {PhaseKind.GREEN: 10, PhaseKind.YELLOW: 4, PhaseKind.ALL_RED: 2}[kind])


if __name__ == "__main__":
    unittest.main()
