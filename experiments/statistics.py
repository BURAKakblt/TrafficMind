"""Descriptive statistics and seed-paired comparisons of experiment records.

Only successful records enter the statistics.  Paired comparisons match a
controller with the reference controller on the same scenario, seed,
duration and priority setting, and only when both runs used the same demand
(fingerprint and route file hash).

``change_pct``    = (value - reference) / |reference| * 100 (None if reference is 0)
``improvement_pct`` = -change_pct for lower-is-better metrics, +change_pct otherwise,
so a positive improvement always means "better than the reference".
"""

from __future__ import annotations

import statistics
from collections import defaultdict
from typing import Any, Iterable

LOWER, HIGHER = "lower_is_better", "higher_is_better"

# (metric path inside the report, direction)
KEY_METRICS: tuple[tuple[str, str], ...] = (
    ("waiting.mean_vehicle_waiting_s", LOWER),
    ("waiting.mean_person_waiting_s", LOWER),
    ("waiting.total_vehicle_waiting_s", LOWER),
    ("waiting.total_person_waiting_s", LOWER),
    ("fairness.max_vehicle_waiting_s", LOWER),
    ("fairness.p95_vehicle_waiting_s", LOWER),
    ("fairness.share_over_threshold", LOWER),
    ("queue.mean_queue_vehicles", LOWER),
    ("queue.max_queue_vehicles", LOWER),
    ("queue.max_queue_length_m", LOWER),
    ("throughput.crossed_vehicles", HIGHER),
    ("throughput.crossed_passengers", HIGHER),
    ("throughput.completed_vehicles", HIGHER),
    ("throughput.completed_passengers", HIGHER),
    ("demand.not_departed_vehicles", LOWER),
    ("demand.mean_insertion_delay_s", LOWER),
    ("demand.mean_demand_delay_vehicle_s", LOWER),
    ("demand.mean_demand_delay_person_s", LOWER),
    ("emissions.co2_g", LOWER),
    ("emergency.total_ambulance_waiting_s", LOWER),
    ("emergency.mean_ambulance_crossing_s", LOWER),
    ("control.fairness_interventions", LOWER),
)
DIRECTIONS = dict(KEY_METRICS)


def _run_metric(record: dict[str, Any], path: str) -> float | None:
    if path == "control.fairness_interventions":
        events = (record.get("control") or {}).get("fairness_interventions")
        return len(events) if isinstance(events, list) else None
    return metric_value(record.get("metrics"), path)


def metric_value(metrics: dict[str, Any] | None, path: str) -> float | None:
    value: Any = metrics
    for part in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(part)
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def describe(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "mean": None, "std": None, "min": None, "max": None}
    return {
        "n": len(values),
        "mean": round(statistics.fmean(values), 4),
        # Sample standard deviation; undefined for a single run.
        "std": round(statistics.stdev(values), 4) if len(values) > 1 else None,
        "min": min(values),
        "max": max(values),
    }


def change_pct(value: float, reference: float) -> float | None:
    return None if reference == 0 else (value - reference) / abs(reference) * 100


def improvement_pct(value: float, reference: float, direction: str) -> float | None:
    change = change_pct(value, reference)
    if change is None:
        return None
    return -change if direction == LOWER else change


def _group_key(record: dict[str, Any]) -> tuple:
    return (record["scenario_id"], record["controller_id"], bool(record["ambulance_priority"]), record["duration_s"])


def summarize(records: Iterable[dict[str, Any]], reference: str = "fixed_time") -> dict[str, Any]:
    records = list(records)
    succeeded = [r for r in records if r["status"] == "success"]
    failed = [r for r in records if r["status"] != "success"]

    groups: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for record in succeeded:
        groups[_group_key(record)].append(record)
    failed_counts: dict[tuple, int] = defaultdict(int)
    for record in failed:
        failed_counts[_group_key(record)] += 1

    group_rows = []
    for key in sorted(set(groups) | set(failed_counts), key=str):
        members = groups.get(key, [])
        scenario, controller, priority, duration = key
        group_rows.append({
            "scenario_id": scenario,
            "controller_id": controller,
            "ambulance_priority": priority,
            "duration_s": duration,
            "n_success": len(members),
            "n_failed": failed_counts.get(key, 0),
            "seeds": sorted(r["seed"] for r in members),
            "metrics": {
                path: describe([v for r in members if (v := _run_metric(r, path)) is not None])
                for path, _ in KEY_METRICS
            },
        })

    return {
        "reference_controller": reference,
        "groups": group_rows,
        "paired": _paired(groups, reference),
        "demand_consistency": demand_consistency(records),
        "failed": [
            {"experiment_id": r["experiment_id"], **{k: (r.get("error") or {}).get(k) for k in ("type", "message")}}
            for r in failed
        ],
    }


def _paired(groups: dict[tuple, list[dict[str, Any]]], reference: str) -> list[dict[str, Any]]:
    rows = []
    for key in sorted(groups, key=str):
        scenario, controller, priority, duration = key
        if controller == reference:
            continue
        reference_runs = {r["seed"]: r for r in groups.get((scenario, reference, priority, duration), [])}
        for path, direction in KEY_METRICS:
            per_seed: dict[int, float | None] = {}
            better = worse = ties = 0
            for record in sorted(groups[key], key=lambda r: r["seed"]):
                ref = reference_runs.get(record["seed"])
                if ref is None or not record.get("demand_fingerprint") or not record.get("route_file_sha256") \
                        or ref.get("demand_fingerprint") != record.get("demand_fingerprint") \
                        or ref.get("route_file_sha256") != record.get("route_file_sha256"):
                    continue
                value, ref_value = _run_metric(record, path), _run_metric(ref, path)
                if value is None or ref_value is None:
                    continue
                improvement = improvement_pct(value, ref_value, direction)
                per_seed[record["seed"]] = None if improvement is None else round(improvement, 2)
                if value == ref_value:
                    ties += 1
                elif (value < ref_value) == (direction == LOWER):
                    better += 1
                else:
                    worse += 1
            if not per_seed:
                continue
            defined = [v for v in per_seed.values() if v is not None]
            rows.append({
                "scenario_id": scenario,
                "controller_id": controller,
                "reference_controller": reference,
                "ambulance_priority": priority,
                "duration_s": duration,
                "metric": path,
                "direction": direction,
                "n_pairs": len(per_seed),
                "mean_improvement_pct": round(statistics.fmean(defined), 2) if defined else None,
                "std_improvement_pct": round(statistics.stdev(defined), 2) if len(defined) > 1 else None,
                "better": better,
                "worse": worse,
                "ties": ties,
                "improvement_pct_by_seed": per_seed,
            })
    return rows


def demand_consistency(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """All controllers of one scenario/seed/duration must share one demand."""

    by_demand: dict[tuple, list[dict[str, Any]]] = defaultdict(list)
    for record in records:
        by_demand[(record["scenario_id"], record["seed"], record["duration_s"])].append(record)
    rows = []
    for (scenario, seed, duration), members in sorted(by_demand.items(), key=str):
        fingerprints = sorted({str(r.get("demand_fingerprint")) for r in members})
        hashes = sorted({str(r.get("route_file_sha256")) for r in members})
        known = "None" not in fingerprints and "None" not in hashes
        rows.append({
            "scenario_id": scenario, "seed": seed, "duration_s": duration,
            "runs": len(members), "fingerprints": fingerprints, "route_hashes": hashes,
            # None: the demand could not be generated (e.g. invalid scenario).
            "consistent": (len(fingerprints) == 1 and len(hashes) == 1) if known else None,
        })
    return rows


def summary_rows(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Long-format rows for summary.csv (one row per group and metric)."""

    paired = {
        (p["scenario_id"], p["controller_id"], p["ambulance_priority"], p["duration_s"], p["metric"]): p
        for p in summary["paired"]
    }
    rows = []
    for group in summary["groups"]:
        for path, stats in group["metrics"].items():
            key = (group["scenario_id"], group["controller_id"], group["ambulance_priority"], group["duration_s"], path)
            pair = paired.get(key, {})
            rows.append({
                "scenario_id": group["scenario_id"],
                "controller_id": group["controller_id"],
                "ambulance_priority": group["ambulance_priority"],
                "duration_s": group["duration_s"],
                "n_success": group["n_success"],
                "n_failed": group["n_failed"],
                "metric": path,
                "direction": DIRECTIONS[path],
                **stats,
                "paired_n": pair.get("n_pairs"),
                "mean_improvement_pct_vs_reference": pair.get("mean_improvement_pct"),
                "better": pair.get("better"),
                "worse": pair.get("worse"),
                "ties": pair.get("ties"),
            })
    return rows
