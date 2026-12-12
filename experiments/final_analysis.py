"""Descriptive statistics for the frozen study. The independent unit is a traffic seed."""

from __future__ import annotations

import argparse
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, median, stdev

from experiments.final_evaluation import CONTROLLERS, PANEL, SCENARIOS, matrix
from experiments.store import ResultStore, csv_row, write_rows
from simulation.metrics.report import flatten

# Two-sided 95% Student t quantiles for the supported 2–5 independent seeds.
T95 = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776}
METRICS = {
    "waiting.mean_person_waiting_s": ("İnsan beklemesi", "s/kişi", False),
    "waiting.mean_vehicle_waiting_s": ("Araç beklemesi", "s/araç", False),
    "demand.mean_demand_delay_person_s": ("Giriş dahil kişi gecikmesi", "s/kişi", False),
    "waiting.total_person_waiting_s": ("Toplam insan beklemesi", "kişi·s", False),
    "waiting.total_vehicle_waiting_s": ("Toplam araç beklemesi", "araç·s", False),
    "fairness.p95_vehicle_waiting_s": ("P95 araç beklemesi", "s", False),
    "fairness.max_vehicle_waiting_s": ("Maksimum araç beklemesi", "s", False),
    "fairness.share_over_threshold": ("90 s üzeri araç oranı", "%", False),
    "scientific.approach_wait_gap_s": ("Yönler arası bekleme farkı", "s", False),
    "throughput.crossed_vehicles": ("Geçen araçlar", "araç", True),
    "throughput.crossed_passengers": ("Geçen yolcular", "kişi", True),
    "queue.mean_queue_vehicles": ("Ortalama kuyruk", "araç", False),
    "queue.max_queue_vehicles": ("Maksimum kuyruk", "araç", False),
    "demand.blocked_at_end_vehicles": ("Girişte bekleyen araçlar", "araç", False),
    "demand.blocked_at_end_passengers": ("Girişte bekleyen yolcular", "kişi", False),
    "scientific.unfinished_due_vehicles": ("Tamamlanmamış araçlar", "araç", False),
    "scientific.unfinished_due_passengers": ("Tamamlanmamış yolcular", "kişi", False),
    "emergency.total_ambulance_waiting_s": ("Ambulans beklemesi", "s", False),
    "emergency.ambulances_cleared": ("Geçen ambulanslar", "ambulans", True),
    "scientific.fairness_interventions": ("Fairness müdahaleleri", "müdahale", None),
    "scientific.green_switches": ("Yeşil faz değişimleri", "değişim", None),
    "scientific.signal_safety_violations": ("Sinyal güvenliği ihlalleri", "ihlal", False),
    "scientific.sumo_emergency_braking_warnings": ("SUMO acil frenleme uyarıları", "uyarı", False),
    "run.wall_clock_s": ("Simülasyon süresi", "s", False),
}
PERSON = next(iter(METRICS))
PRIMARY = (PERSON, "demand.mean_demand_delay_person_s", "waiting.total_person_waiting_s")


def describe(values: list[float]) -> dict:
    n = len(values)
    center = mean(values) if n else None
    sd = stdev(values) if n > 1 else None
    half = T95[n] * sd / math.sqrt(n) if sd is not None and n in T95 else None
    return dict(n=n, mean=center, median=median(values) if n else None, sd=sd,
                min=min(values, default=None), max=max(values, default=None),
                ci95=None if half is None else [center - half, center + half])


def improvement(reference: float, candidate: float, higher: bool | None) -> float | None:
    if not reference or higher is None:
        return None
    return 100 * (candidate - reference) / reference * (1 if higher else -1)


def cohort_key(row: dict, *, include_priority: bool = True) -> tuple | None:
    fingerprint, route = row.get("demand_fingerprint"), row.get("route_file_sha256")
    if not fingerprint or not route:
        return None
    return (row["scenario_id"], row["seed"], row["duration_s"], fingerprint, route,
            row["ambulance_priority"] if include_priority else None)


def _value(row: dict, metric: str) -> float | None:
    value = row["flat"].get(metric)
    return value * 100 if value is not None and METRICS[metric][1] == "%" else value


def _series(rows: list[dict], metric: str) -> dict:
    by_seed = defaultdict(list)
    for row in rows:
        by_seed[row["seed"]].append(_value(row, metric))
    # A full cohort is required for each seed, including any selected scenarios.
    scenarios = {(r["scenario_id"], r["ambulance_priority"]) for r in rows}
    return {seed: mean(values) for seed, values in sorted(by_seed.items())
            if len(values) == len(scenarios) and None not in values}


def _complete_seed_panel(cohorts: list[dict], rows: list[dict]) -> list[dict]:
    expected = {(r["scenario_id"], r["ambulance_priority"]) for r in rows}
    present = defaultdict(set)
    for cohort in cohorts:
        case = next(iter(cohort.values()))
        present[case["seed"]].add((case["scenario_id"], case["ambulance_priority"]))
    return [c for c in cohorts if present[next(iter(c.values()))["seed"]] == expected]


def panel_scope(rows: list[dict], priority: str) -> list[dict]:
    if priority == "main":
        return [r for r in rows if r["ambulance_priority"] == (r["scenario_id"] == SCENARIOS[-1])]
    if priority in {"on", "off"}:
        return [r for r in rows if r["ambulance_priority"] == (priority == "on")]
    return rows


def analyze(records: list[dict], metric: str = PERSON, *, scenario: str = "", seed: int | None = None,
            priority: str = "main", reference: str = CONTROLLERS[0]) -> dict:
    scopes = panel_scope([r for r in records if (not scenario or r["scenario_id"] == scenario)
                          and (seed is None or r["seed"] == seed)], priority)
    cohorts = defaultdict(dict)
    for row in scopes:
        key = cohort_key(row)
        if row["status"] == "success" and key is not None:
            cohorts[key][row["controller_id"]] = {**row, "flat": flatten(row["metrics"])}
    matched = _complete_seed_panel(
        [c for c in cohorts.values() if set(c) == set(CONTROLLERS)], scopes
    )
    stats = {}
    for controller in CONTROLLERS:
        rows = [c[controller] for c in matched]
        values = _series(rows, metric)
        people = sum(r["flat"]["waiting.population_passengers"] for r in rows)
        stats[controller] = {**describe(list(values.values())), "seeds": values,
                             "person_weighted_mean": (sum(r["flat"]["waiting.total_person_waiting_s"] for r in rows)
                                                      / people if people else None)}
    return {
        "metric": metric, "reference": reference, "stats": stats, "cohorts": len(matched),
        "scenarios": len({r["scenario_id"] for r in scopes}),
        "seeds": len({r["seed"] for r in scopes}),
        "successful": sum(r["status"] == "success" for r in scopes), "attempted": len(scopes),
        "human_vs": {
            controller: _comparison(matched, metric, controller, "human_centric_dqn")
            for controller in CONTROLLERS[:-1]
        },
        "person_vs": {
            controller: _comparison(matched, PERSON, controller, "human_centric_dqn")
            for controller in CONTROLLERS[:-1]
        },
        "vs_reference": {controller: _comparison(matched, metric, reference, controller)
                         for controller in CONTROLLERS if controller != reference},
    }


def _comparison(matched: list[dict], metric: str, reference: str, candidate: str) -> dict:
    left = _series([c[reference] for c in matched], metric)
    right = _series([c[candidate] for c in matched], metric)
    seeds = sorted(left.keys() & right.keys())
    ref = mean(left[s] for s in seeds) if seeds else None
    new = mean(right[s] for s in seeds) if seeds else None
    differences = {s: right[s] - left[s] for s in seeds}
    higher = METRICS[metric][2]
    return {"reference": ref, "candidate": new,
            "improvement_pct": improvement(ref, new, higher) if seeds else None,
            "candidate_minus_reference": describe(list(differences.values())),
            "seed_differences": differences}


def priority_analysis(records: list[dict], metric: str) -> dict:
    by_demand = defaultdict(dict)
    for row in records:
        key = cohort_key(row, include_priority=False)
        if row["scenario_id"] == SCENARIOS[-1] and key and row["status"] == "success":
            by_demand[key][(row["controller_id"], row["ambulance_priority"])] = {
                **row, "flat": flatten(row["metrics"]),
            }
    return {controller: _comparison([
        {"off": rows[controller, False], "on": rows[controller, True]} for rows in by_demand.values()
        if (controller, False) in rows and (controller, True) in rows
    ], metric, "off", "on") for controller in CONTROLLERS}


def export(directory: Path = PANEL) -> None:
    store = ResultStore(directory)
    records = store.latest()
    if {r["experiment_id"] for r in records} != {spec.experiment_id for spec in matrix()}:
        raise ValueError("Matrix is incomplete")
    if not (directory / "model_hashes.json").is_file():
        raise ValueError("Final model hashes have not been verified")
    store.write_json("results.json", records)
    rows = []
    for record in records:
        rows.append({**csv_row(record), "model_sha256": record.get("model_sha256"),
                     "attempt_wall_clock_s": record.get("attempt_wall_clock_s") or
                     (record.get("error") or {}).get("attempt_wall_clock_s")})
    write_rows(directory / "results.csv", rows)
    summaries, comparisons, deltas = {}, [], []
    for scenario in ("", *SCENARIOS):
        for priority in ("main", "on", "off"):
            if not any(panel_scope([r], priority) for r in records if not scenario or r["scenario_id"] == scenario):
                continue
            scope = scenario or "overall"
            summaries.setdefault(scope, {})[priority] = {}
            for metric in METRICS:
                result = analyze(records, metric, scenario=scenario, priority=priority)
                summaries[scope][priority][metric] = result
                identifiers = dict(scenario=scope, priority=priority, metric=metric, unit=METRICS[metric][1])
                comparisons.extend({**identifiers, "controller": controller, **value}
                                   for controller, value in result["stats"].items())
                deltas.extend({**identifiers, "reference": controller, **flatten(value)}
                              for controller, value in result["human_vs"].items())
    store.write_json("summary.json", {
        "method": "Equal-scenario seed means; Student t 95%; differences are candidate minus reference",
        "metrics": METRICS,
        "panels": summaries,
        "ambulance_on_vs_off": {metric: priority_analysis(records, metric) for metric in METRICS},
    })
    write_rows(directory / "summary.csv", comparisons)
    write_rows(directory / "improvements.csv", deltas)
    write_rows(directory / "algorithm_comparison.csv", [r for r in comparisons if r["scenario"] == "overall"])
    write_rows(directory / "ambulance_comparison.csv", [
        {"metric": metric, "controller": controller, **flatten(row)}
        for metric in METRICS for controller, row in priority_analysis(records, metric).items()
    ])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=PANEL)
    export(parser.parse_args().directory)
