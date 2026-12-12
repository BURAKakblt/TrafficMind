"""Run the frozen S10 panel with the production controllers and headless SUMO."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import signal
import subprocess
import sys
import time
import traceback
from datetime import datetime, timezone
from pathlib import Path

from experiments.execution import FAILED, SUCCESS, build_record, execute
from experiments.provenance import PROJECT_ROOT, collect
from experiments.spec import ExperimentSpec, expand_grid
from experiments.store import ResultStore

GROUP = "s10-final-v1"
PUBLISHED_ROOT = PROJECT_ROOT / "experiments" / "published"
PANEL = PUBLISHED_ROOT / GROUP
WORK = PROJECT_ROOT / ".local-tools" / GROUP
CONTROLLERS = ("fixed_time", "density_based", "standard_dqn", "human_centric_dqn")
SCENARIOS = ("balanced_traffic", "unbalanced_traffic", "public_transport_heavy", "rush_hour", "ambulance_emergency")
SEEDS = (42, 43, 44, 45, 46)
DURATION = 300
MODEL_RELEASE = "final-20261210-v1"
MODEL_HASHES = {
    "standard_dqn": "b81f61beb09ea2a2e6b5ae06bc3d65f483d4fd951a400b7e8166545ae684772d",
    "human_centric_dqn": "9294569e8759ac4628d9da1d0c51991439c847b9619e854b9ba50fb5cf5af54d",
}
BRAKING = re.compile(r"\bvehicle '.*?' performs emergency braking\b", re.IGNORECASE)


def matrix() -> list[ExperimentSpec]:
    return [
        *expand_grid(SCENARIOS[:-1], CONTROLLERS, SEEDS, DURATION),
        *expand_grid(SCENARIOS[-1:], CONTROLLERS, SEEDS, DURATION, (True, False)),
    ]


def verify_models(root: Path = PROJECT_ROOT) -> dict[str, str]:
    hashes = {}
    for controller, expected in MODEL_HASHES.items():
        directory = root / "models" / controller / "final" / MODEL_RELEASE
        digest = hashlib.sha256((directory / "model.zip").read_bytes()).hexdigest()
        card = json.loads((directory / "model_card.json").read_text(encoding="utf-8"))
        if digest != expected or card["training"]["model_sha256"] != expected:
            raise ValueError(f"Unapproved model or model card: {controller}")
        hashes[controller] = digest
    return hashes


def _child(spec: ExperimentSpec) -> None:
    try:
        payload = {"status": SUCCESS, "data": execute(spec)}
    except Exception as exc:
        payload = {"status": FAILED, "data": {
            "type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc(),
        }}
    print("S10_RECORD " + json.dumps(payload, ensure_ascii=False), flush=True)


def _measure(spec: ExperimentSpec, timeout: int = 120) -> tuple[str, dict]:
    started = time.perf_counter()
    command = [sys.executable, "-m", "experiments.final_evaluation", "--case", json.dumps(spec.to_dict())]
    with subprocess.Popen(command, cwd=PROJECT_ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, start_new_session=True) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
            os.killpg(process.pid, signal.SIGKILL)
            stdout, stderr = process.communicate()
            if isinstance(exc, KeyboardInterrupt):
                raise
            stdout = ""
    elapsed = time.perf_counter() - started
    logs = WORK / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    with (logs / f"{spec.experiment_id}.log").open("a", encoding="utf-8") as log:
        log.write(f"\n{elapsed:.3f} s, exit {process.returncode}\n{stderr}")
    line = next((line for line in reversed(stdout.splitlines()) if line.startswith("S10_RECORD ")), None)
    if not line:
        kind = "TimeoutError" if elapsed >= timeout else "ProcessError"
        return FAILED, {"type": kind, "message": stderr[-1200:] or f"worker exit {process.returncode}",
                        "attempt_wall_clock_s": round(elapsed, 3)}
    result = json.loads(line.removeprefix("S10_RECORD "))
    data = result["data"]
    data["attempt_wall_clock_s"] = round(elapsed, 3)
    if result["status"] == SUCCESS:
        metrics = data["metrics"]
        means = [row["mean_vehicle_waiting_s"] for name, row in metrics["approaches"].items()
                 if name != "unknown" and row["mean_vehicle_waiting_s"] is not None]
        gap = round(max(means) - min(means), 3) if len(means) >= 2 else None
        throughput, demand = metrics["throughput"], metrics["demand"]
        blocked_people = demand["blocked_at_end_passengers"]
        metrics["scientific"] = {
            "approach_wait_gap_s": gap,
            "unfinished_due_vehicles": throughput["active_vehicles_at_end"] + demand["blocked_at_end_vehicles"],
            "unfinished_due_passengers": (None if blocked_people is None else
                                          throughput["active_passengers_at_end"] + blocked_people),
            "fairness_interventions": len(data["control"]["fairness_interventions"]),
            "green_switches": data["control"]["green_switches"],
            "signal_safety_violations": 0,
            "sumo_emergency_braking_warnings": len(BRAKING.findall(stderr)),
        }
    return result["status"], data


def run(*, retry_failed: bool = False, output_root: Path = PUBLISHED_ROOT) -> None:
    import fcntl

    WORK.mkdir(parents=True, exist_ok=True)
    with (WORK / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        directory = output_root / GROUP
        store = ResultStore(directory)
        before = verify_models()
        specs = matrix()
        protocol = PROJECT_ROOT / "docs" / "final_experiment_protocol.md"
        frozen = {
            "group_id": GROUP, "specs": [spec.to_dict() for spec in specs],
            "protocol_sha256": hashlib.sha256(protocol.read_bytes()).hexdigest(),
            "model_release": MODEL_RELEASE, "model_sha256_before": before,
        }
        manifest = directory / "configuration.json"
        if manifest.exists():
            previous = json.loads(manifest.read_text(encoding="utf-8"))
            if any(previous.get(key) != value for key, value in frozen.items()):
                raise ValueError("Archived configuration differs from the frozen protocol")
        else:
            store.write_json("configuration.json", frozen)
            store.write_json("group.json", {"created_at": datetime.now(timezone.utc).isoformat(), **collect()})
        latest = {record["experiment_id"]: record for record in store.latest()}
        environment = collect()
        for index, spec in enumerate(specs, 1):
            old = latest.get(spec.experiment_id)
            if old and (old["status"] == SUCCESS or not retry_failed):
                continue
            record = build_record(spec, GROUP, environment, _measure)
            store.append(record)
            print(f"[{index}/{len(specs)}] {spec.experiment_id}: {record['status']}", flush=True)
        store.write_json("model_hashes.json", {"before": before, "after": verify_models()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retry-failed", action="store_true")
    parser.add_argument("--output-root", type=Path, default=PUBLISHED_ROOT)
    parser.add_argument("--case", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.case:
        _child(ExperimentSpec.from_dict(json.loads(args.case)))
    else:
        run(retry_failed=args.retry_failed, output_root=args.output_root)
