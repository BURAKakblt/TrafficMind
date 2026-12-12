"""Run one experiment, in-process or isolated in a child process with a timeout."""

from __future__ import annotations

import hashlib
import multiprocessing
import traceback
import uuid
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Callable

from experiments.spec import ExperimentSpec


SUCCESS = "success"
FAILED = "failed"


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def demand_identity(spec: ExperimentSpec) -> dict[str, Any]:
    """Fingerprint and route file hash of the demand a spec will use."""

    from simulation.scenarios import get_scenario, materialize

    scenario = get_scenario(spec.scenario_id).with_overrides(duration_s=spec.duration_s, seed=spec.seed)
    files = materialize(scenario)
    return {"demand_fingerprint": files.fingerprint, "route_file_sha256": _sha256(files.route_path)}


def execute(spec: ExperimentSpec) -> dict[str, Any]:
    """Run ``spec`` in this process and return the measured part of a record."""

    from simulation.controllers.emergency import EmergencyPriorityConfig
    from simulation.controllers.registry import create_controller
    from simulation.controllers.runner import run_controlled
    from simulation.metrics import MetricsConfig
    from simulation.scenarios import build_settings, get_scenario, materialize, planned_demand

    scenario = get_scenario(spec.scenario_id).with_overrides(duration_s=spec.duration_s, seed=spec.seed)
    files = materialize(scenario)
    priority = EmergencyPriorityConfig(**(spec.priority_config or {})) if spec.ambulance_priority else None
    controller = create_controller(spec.controller_id, spec.controller_params)
    card = getattr(controller, "card", None)
    training_seed = card.training.get("training_seed") if card is not None else None
    if training_seed is not None and spec.training_seed is not None and spec.training_seed != training_seed:
        raise ValueError("Belirtilen eğitim seed’i model kartıyla uyuşmuyor.")
    metrics = run_controlled(
        build_settings(scenario),
        spec.duration_s,
        controller,
        emergency=priority,
        planned=planned_demand(scenario),
        metrics_config=MetricsConfig(spec.waiting_threshold_s),
    )
    return {
        "training_seed": training_seed if training_seed is not None else spec.training_seed,
        "model_sha256": card.training.get("model_sha256") if card is not None else None,
        "scenario_parameters": scenario.to_dict(),
        "controller_parameters": metrics.controller_parameters,
        "priority_settings": None if priority is None else {**asdict(priority), "policy": priority.policy.value},
        "passenger_assumptions": scenario.passengers.as_dict(),
        "metrics_config": {"waiting_threshold_s": spec.waiting_threshold_s},
        "demand_fingerprint": files.fingerprint,
        "route_file_sha256": _sha256(files.route_path),
        "control": {
            "green_switches": metrics.green_switches,
            "request_statuses": metrics.request_statuses,
            "fairness_interventions": metrics.fairness_interventions,
        },
        "metrics": metrics.report,
    }


def _child(spec_data: dict[str, Any], connection) -> None:
    try:
        connection.send(("ok", execute(ExperimentSpec.from_dict(spec_data))))
    except BaseException as exc:  # report everything, including SUMO/TraCI errors
        connection.send(("error", {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}))
    finally:
        connection.close()


def run_isolated(spec: ExperimentSpec, timeout_s: float) -> tuple[str, dict[str, Any]]:
    """Run in a fresh process; a crash or hang only fails this experiment."""

    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=_child, args=(spec.to_dict(), sender), daemon=True)
    process.start()
    sender.close()
    try:
        if receiver.poll(timeout_s):
            kind, payload = receiver.recv()
            process.join(10)
            return (SUCCESS, payload) if kind == "ok" else (FAILED, payload)
        return FAILED, {"type": "TimeoutError", "message": f"no result within {timeout_s:g}s", "traceback": None}
    except EOFError:
        process.join(10)
        return FAILED, {"type": "ProcessError", "message": f"worker exited with code {process.exitcode}", "traceback": None}
    finally:
        if process.is_alive():
            process.terminate()
            process.join(5)
        receiver.close()


def build_record(
    spec: ExperimentSpec,
    group_id: str,
    environment: dict[str, Any],
    runner: Callable[[ExperimentSpec], tuple[str, dict[str, Any]]],
) -> dict[str, Any]:
    started = _now()
    status, payload = runner(spec)
    record: dict[str, Any] = {
        "experiment_id": spec.experiment_id,
        "run_uid": uuid.uuid4().hex,
        "group_id": group_id,
        "started_at": started,
        "finished_at": _now(),
        "status": status,
        "error": None,
        "scenario_id": spec.scenario_id,
        "controller_id": spec.controller_id,
        "seed": spec.seed,
        "training_seed": spec.training_seed,
        "duration_s": spec.duration_s,
        "ambulance_priority": spec.ambulance_priority,
        "spec": spec.to_dict(),
        "environment": environment,
    }
    if status == SUCCESS:
        record.update(payload)
    else:
        record["error"] = payload
        record["metrics"] = None
        try:  # still record which demand the run should have used
            record.update(demand_identity(spec))
        except Exception:
            record.update({"demand_fingerprint": None, "route_file_sha256": None})
    return record
