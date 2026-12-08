from pathlib import Path
import csv
import tempfile
import unittest

from experiments.execution import FAILED, SUCCESS, execute
from experiments.run_experiments import run_grid, write_outputs
from experiments.spec import ExperimentSpec, expand_grid
from experiments.statistics import LOWER, HIGHER, describe, improvement_pct, summarize
from experiments.store import ResultStore
from simulation.adapters.models import (
    ApproachState,
    ControlMode,
    IntersectionState,
    PhaseKind,
    SignalState,
    SimulationSnapshot,
    ThroughputState,
    VehicleState,
)
from simulation.metrics import MetricsCollector, MetricsConfig, PlannedVehicle
from simulation.metrics.definitions import percentile


def vehicle(vid, speed, passengers=1, approach="north", delay=0.0, co2=1000.0, vclass="passenger"):
    return VehicleState(vid, "car", vclass, passengers, 0, 0, 0, speed, 0, "north_in", "north_in_0", approach,
                        depart_delay_s=delay, co2_mg_s=co2)


def snapshot(time, vehicles, queue=0, pending=(), departed=0):
    approaches = {
        name: ApproachState(name, 0, 0, queue if name == "north" else 0, queue * 7.0 if name == "north" else 0.0, 0.0, 0.0)
        for name in ("north", "south")
    }
    signal = SignalState("center", ControlMode.MANAGED, PhaseKind.GREEN, 0, "ns", "", 0, None)
    intersection = IntersectionState("center", approaches, 0, signal, False, [], [], ThroughputState(0, 0, 0, 0))
    return SimulationSnapshot(time, int(time), 42, departed, 0, len(vehicles), list(vehicles), intersection,
                              len(pending), tuple(pending))


def run_example(planned=None, threshold=2.5):
    """Car A (1 person) and bus B (40 people), dt = 1 s.

    t1: A halted, B moving   -> A 1
    t2: A halted, B halted   -> A 2, B 1
    t3: A moving, B halted   -> B 2   (C blocked from now on)
    t4: A arrived, B halted  -> B 3
    """
    collector = MetricsCollector(("north", "south"), MetricsConfig(threshold), planned)
    collector.observe(snapshot(0, []), 0)
    steps = [
        [vehicle("A", 0, delay=0.5), vehicle("B", 5, 40, "south", delay=0.8)],
        [vehicle("A", 0), vehicle("B", 0, 40, "south")],
        [vehicle("A", 3), vehicle("B", 0, 40, "south")],
        [vehicle("B", 0, 40, "south")],
    ]
    queues = [1, 2, 1, 1]
    for t, (vehicles, queue) in enumerate(zip(steps, queues), 1):
        final = snapshot(t, vehicles, queue, ("C",) if t >= 3 else (), departed=2)
        collector.observe(final, 1.0)
    return collector.report(final)


class CollectorTests(unittest.TestCase):
    def test_waiting_is_integrated_per_vehicle_and_person_weighted(self) -> None:
        report = run_example()
        waiting = report.waiting
        self.assertEqual((waiting.total_vehicle_waiting_s, waiting.total_person_waiting_s), (5.0, 122.0))
        self.assertEqual(waiting.mean_vehicle_waiting_s, 2.5)
        self.assertEqual(waiting.mean_person_waiting_s, round(122 / 41, 3))
        self.assertEqual(waiting.mean_vehicle_waiting_completed_s, 2.0)  # only A completed
        self.assertEqual(report.approaches["south"].mean_person_waiting_s, 3.0)

    def test_fairness_queue_throughput_and_co2(self) -> None:
        report = run_example()
        fairness = report.fairness
        self.assertEqual((fairness.max_vehicle_waiting_s, fairness.p95_vehicle_waiting_s), (3.0, 2.95))
        self.assertEqual((fairness.vehicles_over_threshold, fairness.share_over_threshold), (1, 0.5))
        self.assertEqual((report.queue.mean_queue_vehicles, report.queue.max_queue_vehicles), (1.25, 2))
        self.assertEqual(report.queue.max_queue_length_m, 14.0)
        throughput = report.throughput
        self.assertEqual((throughput.completed_vehicles, throughput.completed_passengers), (1, 1))
        self.assertEqual((throughput.active_vehicles_at_end, throughput.active_passengers_at_end), (1, 40))
        # 7 vehicle-steps x 1000 mg/s x 1 s = 7 g
        self.assertEqual(report.emissions.co2_g, 7.0)

    def test_insertion_and_demand_delay_with_planned_demand(self) -> None:
        planned = [PlannedVehicle("A", 0.5, 1), PlannedVehicle("B", 0.2, 40), PlannedVehicle("C", 2.0, 1)]
        demand = run_example(planned).demand
        self.assertEqual((demand.planned_vehicles, demand.not_departed_vehicles), (3, 1))
        self.assertEqual((demand.blocked_at_end_vehicles, demand.not_yet_due_vehicles), (1, 0))
        self.assertEqual(demand.blocked_vehicle_seconds, 2.0)
        # inserted 0.5 + 0.8, C still blocked for 4 - 2 = 2 s
        self.assertEqual(demand.insertion_delay_vehicle_s, 3.3)
        self.assertEqual(demand.insertion_delay_person_s, 34.5)
        self.assertEqual(demand.mean_insertion_delay_s, 1.1)
        self.assertEqual(demand.mean_demand_delay_vehicle_s, round((3.3 + 5) / 3, 3))
        self.assertEqual(demand.mean_demand_delay_person_s, round((34.5 + 122) / 42, 3))

    def test_unmeasurable_values_are_none_not_zero(self) -> None:
        demand = run_example(planned=None).demand
        self.assertIsNone(demand.insertion_delay_vehicle_s)  # C's planned depart is unknown
        self.assertIsNone(demand.mean_demand_delay_person_s)

        empty = MetricsCollector(("north",))
        empty.observe(snapshot(0, []), 0)
        empty.observe(snapshot(1, []), 1.0)
        report = empty.report(snapshot(1, []))
        self.assertIsNone(report.waiting.mean_vehicle_waiting_s)
        self.assertIsNone(report.waiting.mean_person_waiting_s)
        self.assertIsNone(report.fairness.p95_vehicle_waiting_s)
        self.assertIsNone(report.fairness.share_over_threshold)

        no_co2 = MetricsCollector(("north",))
        no_co2.observe(snapshot(1, [vehicle("A", 0, co2=None)]), 1.0)
        self.assertIsNone(no_co2.report(snapshot(1, [])).emissions.co2_g)

    def test_percentile_and_threshold_validation(self) -> None:
        self.assertEqual(percentile([1, 2, 3, 4], 50), 2.5)
        self.assertIsNone(percentile([], 95))
        with self.assertRaises(ValueError):
            MetricsConfig(0)


class StatisticsTests(unittest.TestCase):
    def record(self, controller, seed, value, status="success", fingerprint="f"):
        metrics = {"waiting": {"mean_vehicle_waiting_s": value}, "throughput": {"crossed_vehicles": value}}
        return {"experiment_id": f"{controller}{seed}", "scenario_id": "s", "controller_id": controller,
                "ambulance_priority": False, "duration_s": 300.0, "seed": seed, "status": status,
                "metrics": metrics if status == "success" else None, "demand_fingerprint": fingerprint,
                "route_file_sha256": "h", "error": None if status == "success" else {"type": "X", "message": "m"}}

    def test_describe_and_direction_aware_improvement(self) -> None:
        self.assertEqual(describe([1, 2, 3]), {"n": 3, "mean": 2.0, "std": 1.0, "min": 1, "max": 3})
        self.assertIsNone(describe([5])["std"])
        self.assertEqual(improvement_pct(80, 100, LOWER), 20)
        self.assertEqual(improvement_pct(80, 100, HIGHER), -20)
        self.assertIsNone(improvement_pct(5, 0, LOWER))

    def test_paired_by_seed_and_failures_excluded(self) -> None:
        records = [
            self.record("fixed_time", 1, 10), self.record("density_based", 1, 5),
            self.record("fixed_time", 2, 20), self.record("density_based", 2, 30),
            self.record("fixed_time", 3, 10), self.record("density_based", 3, 0, status="failed"),
            self.record("fixed_time", 4, 10), self.record("density_based", 4, 1, fingerprint="other"),
        ]
        summary = summarize(records)
        density = next(g for g in summary["groups"] if g["controller_id"] == "density_based")
        self.assertEqual((density["n_success"], density["n_failed"]), (3, 1))
        pair = next(p for p in summary["paired"] if p["metric"] == "waiting.mean_vehicle_waiting_s")
        # seed 1: +50 %, seed 2: -50 %; seed 3 failed, seed 4 used other demand
        self.assertEqual(pair["improvement_pct_by_seed"], {1: 50.0, 2: -50.0})
        self.assertEqual((pair["better"], pair["worse"], pair["mean_improvement_pct"]), (1, 1, 0.0))
        self.assertEqual(len(summary["failed"]), 1)


class ExperimentStoreTests(unittest.TestCase):
    def test_failures_are_recorded_and_success_is_resumed(self) -> None:
        specs = expand_grid(["balanced_traffic"], ["fixed_time", "density_based"], [42], 60)
        calls = []

        def fake_runner(spec):
            calls.append(spec.controller_id)
            if spec.controller_id == "density_based":
                return FAILED, {"type": "RuntimeError", "message": "boom", "traceback": None}
            return SUCCESS, {"metrics": {"waiting": {"mean_vehicle_waiting_s": 1.0}},
                             "demand_fingerprint": "f", "route_file_sha256": "h"}

        with tempfile.TemporaryDirectory() as tmp:
            store = ResultStore(Path(tmp))
            run_grid(specs, store, "g", fake_runner, log=lambda _: None)
            run_grid(specs, store, "g", fake_runner, log=lambda _: None)  # resume
            self.assertEqual(calls, ["fixed_time", "density_based", "density_based"])
            summary = write_outputs(store, {"group_id": "g", "invocations": []})
            self.assertEqual(len(summary["failed"]), 1)
            with (Path(tmp) / "results.csv").open() as handle:
                rows = list(csv.DictReader(handle))
            failed = next(r for r in rows if r["status"] == "failed")
            # A failed run has no metrics: empty cells, never zeros.
            self.assertEqual((failed["error_type"], failed["metrics.waiting.mean_vehicle_waiting_s"]), ("RuntimeError", ""))
            self.assertTrue((Path(tmp) / "experiment_notes.md").read_text().startswith("# Deney notları"))


class ExperimentIntegrationTests(unittest.TestCase):
    def test_single_experiment_report_is_consistent(self) -> None:
        payload = execute(ExperimentSpec("public_transport_heavy", "fixed_time", 42, 120))
        metrics = payload["metrics"]
        waiting, throughput, demand = metrics["waiting"], metrics["throughput"], metrics["demand"]
        self.assertEqual(waiting["population_vehicles"], demand["departed_vehicles"])
        self.assertEqual(throughput["completed_vehicles"] + throughput["active_vehicles_at_end"],
                         waiting["population_vehicles"])
        self.assertEqual(demand["planned_vehicles"],
                         demand["departed_vehicles"] + demand["not_departed_vehicles"])
        self.assertGreater(metrics["emissions"]["co2_g"], 0)
        self.assertEqual(len(payload["route_file_sha256"]), 64)


if __name__ == "__main__":
    unittest.main()
