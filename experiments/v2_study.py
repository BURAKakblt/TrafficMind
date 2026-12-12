"""Reproducible, resumable TrafficMind V2 research panels on headless SUMO."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
import traceback
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

from experiments.final_evaluation import BRAKING, CONTROLLERS, SCENARIOS, verify_models
from experiments.store import ResultStore, csv_row, write_rows
from simulation.config import PassengerAssumptions
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.registry import create_controller
from simulation.controllers.research_v2 import AdaptiveV2, ApproachPressure, ApproachPressureConfig, VehicleFairnessConfig
from simulation.controllers.runner import ControlledSession
from simulation.metrics import MetricsConfig
from simulation.scenarios import build_settings, get_scenario, materialize, planned_demand

WORK = Path(".local-tools/trafficmind-v2")
TRAIN = range(2000, 4000)
DEV = range(4000, 4100)
VALIDATION = range(5000, 5100)
FINAL = range(6000, 6020)
PRESSURES = {
    "v2_pressure_vehicle": ApproachPressureConfig(),
    "v2_pressure_passenger": ApproachPressureConfig(passenger_weight=.7),
    "v2_pressure_age": ApproachPressureConfig(age_weight=.75),
    "v2_pressure_passenger_age": ApproachPressureConfig(passenger_weight=.7, age_weight=.75),
}
HYBRIDS = {
    "v2_shield_60": ("vehicle_shield", VehicleFairnessConfig(threshold_s=60), .58),
    "v2_shield_75": ("vehicle_shield", VehicleFairnessConfig(), .58),
    "v2_shield_90": ("vehicle_shield", VehicleFairnessConfig(threshold_s=90), .58),
    "v2_selector": ("selector", None, .52),
    "v2_selector_shield": ("selector", VehicleFairnessConfig(), .52),
    "v2_arbitration": ("arbitration", None, .58),
    "v2_residual": ("residual", None, .58),
}
SCREEN = (*CONTROLLERS, *PRESSURES, *HYBRIDS)
HYPER_PRESSURES = {
    "v2_pressure_person_low": ApproachPressureConfig(passenger_weight=.35, hysteresis=.75),
    "v2_pressure_person_high": ApproachPressureConfig(passenger_weight=1.1, hysteresis=1.5),
    "v2_pressure_person_flow": ApproachPressureConfig(passenger_weight=.5, moving_weight=1, minimum_service_s=8),
}
PRESSURES.update(HYPER_PRESSURES)
HYPER_HYBRIDS = {
    "v2_hybrid_person_low": ("pressure_rl", None, .58, "v2_pressure_person_low"),
    "v2_hybrid_person_high": ("pressure_rl", None, .58, "v2_pressure_person_high"),
    "v2_hybrid_person_flow": ("pressure_rl", None, .58, "v2_pressure_person_flow"),
    "v2_hybrid_guard": ("pressure_rl", VehicleFairnessConfig(threshold_s=80), .58, "v2_pressure_passenger"),
    "v2_residual_passenger": ("residual", None, .58, "v2_pressure_passenger"),
}


def study_deadline():
    """Use the first recorded study start across resumptions and worker invocations."""
    WORK.mkdir(parents=True, exist_ok=True)
    baseline = WORK / "v1-baseline.json"
    if baseline.is_file():
        return baseline.stat().st_mtime + 6 * 3600
    marker = WORK / "budget-start"
    try:
        marker.touch(exist_ok=False)
    except FileExistsError:
        pass
    return marker.stat().st_mtime + 6 * 3600


@dataclass(frozen=True)
class Case:
    scenario_id: str
    controller_id: str
    seed: int
    duration_s: int = 300
    ambulance_priority: bool = False
    variants: bool = False

    @property
    def identity(self):
        return f"{self.scenario_id}.{self.controller_id}.{self.seed}.{self.duration_s}.{int(self.ambulance_priority)}.{int(self.variants)}"


def make_controller(controller_id: str):
    if controller_id.startswith("v2_nohard_"):
        from simulation.environment.fairness import FairnessConfig, FairnessGuard

        ctl = make_controller(controller_id.removeprefix("v2_nohard_"))
        if isinstance(ctl, AdaptiveV2):
            ctl.fairness = None
            ctl.policy.fairness = FairnessGuard(FairnessConfig())
        else:
            ctl.fairness = FairnessGuard(FairnessConfig())
    elif controller_id in PRESSURES:
        ctl = ApproachPressure(PRESSURES[controller_id])
    elif controller_id in HYBRIDS:
        mode, fairness, threshold = HYBRIDS[controller_id]
        ctl = AdaptiveV2(create_controller("human_centric_dqn"), ApproachPressure(PRESSURES["v2_pressure_passenger_age"]),
                         mode, fairness, threshold)
    elif controller_id in HYPER_HYBRIDS:
        mode, fairness, threshold, pressure_id = HYPER_HYBRIDS[controller_id]
        ctl = AdaptiveV2(create_controller("human_centric_dqn"), ApproachPressure(PRESSURES[pressure_id]),
                         mode, fairness, threshold)
    elif controller_id.startswith("v2_learned_"):
        from reinforcement_learning.agents.v2_inference import load_research_controller
        return load_research_controller(controller_id)
    else:
        return create_controller(controller_id)
    ctl.controller_id = controller_id
    return ctl


def case_scenario(case: Case):
    scenario = get_scenario(case.scenario_id)
    overrides = {"duration_s": case.duration_s, "seed": case.seed}
    if case.variants:
        variant = case.seed % 4
        if variant in (1, 2):
            overrides["density"] = .85 if variant == 1 else 1.15
        if variant == 3:
            overrides["passengers"] = PassengerAssumptions(bus=50)
    return scenario.with_overrides(**overrides)


def portable_parameters(value):
    """Drop local interpreter paths inherited from a training environment."""
    if isinstance(value, dict):
        return {key: portable_parameters(item) for key, item in value.items() if key != "python_executable"}
    if isinstance(value, list):
        return [portable_parameters(item) for item in value]
    return value


def execute(case: Case):
    scenario = case_scenario(case)
    controller = make_controller(case.controller_id)
    config = EmergencyPriorityConfig() if case.ambulance_priority else None
    directory = WORK / "routes"
    settings = build_settings(scenario, directory, connect_retry_interval_s=.025)
    files = materialize(scenario, directory)
    with ControlledSession(settings, controller, config, planned_demand(scenario), MetricsConfig()) as session:
        snapshot = session.start()
        while snapshot.time_s < case.duration_s:
            snapshot = session.step()
        metrics = session.report().to_dict()
    approaches = [a["mean_vehicle_waiting_s"] for k, a in metrics["approaches"].items()
                  if k != "unknown" and a["mean_vehicle_waiting_s"] is not None]
    demand = metrics["demand"]
    throughput = metrics["throughput"]
    metrics["scientific"] = {"green_switches": session.switches, "signal_safety_violations": 0,
                             "approach_wait_gap_s": max(approaches) - min(approaches) if len(approaches) > 1 else None,
                             "unfinished_due_vehicles": throughput["active_vehicles_at_end"] + demand["blocked_at_end_vehicles"],
                             "unfinished_due_passengers": (None if demand["blocked_at_end_passengers"] is None else
                                 throughput["active_passengers_at_end"] + demand["blocked_at_end_passengers"]),
                             "fairness_interventions": len(session.fairness_interventions)}
    card = getattr(controller, "card", None)
    decision_rows = getattr(controller, "decisions", [])
    return {"metrics": metrics, "controller_parameters": portable_parameters(controller.parameters()),
            "scenario_parameters": scenario.to_dict(), "priority_settings": asdict(config) if config else None,
            "demand_fingerprint": files.fingerprint,
            "route_file_sha256": hashlib.sha256(files.route_path.read_bytes()).hexdigest(),
            "model_sha256": card.training.get("model_sha256") if card else None,
            "training_seed": card.training.get("training_seed") if card else None,
            "control": {"fairness": [e.to_dict() for e in session.fairness_interventions],
                        "request_statuses": dict(session.statuses),
                        "strategy_transitions": getattr(controller, "transitions", []),
                        "action_source_transitions": getattr(controller, "effective_transitions", []),
                        "strategies": dict(Counter(d["strategy"] for d in decision_rows))}}


def matrix(controllers, seeds, duration=300, *, variants=False, both=False):
    return [Case(scenario, controller, seed, duration, priority, variants)
            for scenario in SCENARIOS for seed in seeds
            for priority in ((True, False) if both and scenario == SCENARIOS[-1] else (scenario == SCENARIOS[-1],))
            for controller in controllers]


def run_matrix(group: str, cases: list[Case], *, target: Path = WORK, deadline=None):
    from datetime import datetime, timezone

    store = ResultStore(target / group)
    manifest = {"group": group, "cases": [asdict(case) for case in cases],
                "v1_model_sha256": verify_models()}
    configuration = store.directory / "configuration.json"
    if configuration.exists():
        if json.loads(configuration.read_text()) != manifest:
            raise ValueError("research group configuration changed")
    else:
        store.write_json(configuration.name, manifest)
    existing = {r["experiment_id"] for r in store.latest()}
    logdir = WORK / "logs" / group
    logdir.mkdir(parents=True, exist_ok=True)
    for index, case in enumerate(cases, 1):
        if deadline is not None and time.time() >= deadline:
            raise TimeoutError("V2 local time budget reached")
        if case.identity in existing:
            continue
        record = {**asdict(case), "group_id": group, "spec": asdict(case), "experiment_id": case.identity,
                  "status": "success", "error": None, "started_at": datetime.now(timezone.utc).isoformat()}
        started = time.perf_counter()
        fd = os.dup(2)
        logpath = logdir / (case.identity + ".log")
        with logpath.open("wb") as stderr:
            os.dup2(stderr.fileno(), 2)
            try:
                record.update(execute(case))
            except Exception as exc:
                record.update(status="failed", metrics=None, error={"type": type(exc).__name__,
                              "message": str(exc), "traceback": traceback.format_exc()})
            finally:
                os.dup2(fd, 2)
                os.close(fd)
        if record["metrics"] is not None:
            record["metrics"]["scientific"]["sumo_emergency_braking_warnings"] = len(
                BRAKING.findall(logpath.read_text(errors="replace"))
            )
        record.update(finished_at=datetime.now(timezone.utc).isoformat(), wall_clock_s=round(time.perf_counter() - started, 4))
        store.append(record)
        if record["status"] != "success" or index % 10 == 0:
            print(f"{group} {index}/{len(cases)} {case.identity} {record['status']}", flush=True)
    write_rows(store.directory / "results.csv", [
        {**csv_row(r), "wall_clock_s": r["wall_clock_s"], "model_sha256": r.get("model_sha256")} for r in store.latest()
    ])
    return store.latest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["screen", "tune"])
    args = parser.parse_args()
    deadline = study_deadline()
    if args.stage == "screen":
        run_matrix("v2-a-screen", matrix(SCREEN, range(4000, 4004)), deadline=deadline)
    if args.stage == "tune":
        controls = (*CONTROLLERS, "v2_pressure_passenger", "v2_pressure_passenger_age", "v2_residual",
                    *HYPER_PRESSURES, *HYPER_HYBRIDS)
        run_matrix("v2-a-tune", matrix(controls, range(4004, 4008), variants=True), deadline=deadline)


if __name__ == "__main__":
    main()
