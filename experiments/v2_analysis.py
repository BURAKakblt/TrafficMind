"""Paired V2 summaries clustered by traffic seed, with score and safety tolerances."""

from __future__ import annotations

import random
from collections import defaultdict
from statistics import mean, median, quantiles, stdev

from experiments.final_analysis import METRICS, PERSON, cohort_key, improvement
from experiments.v2_study import SCENARIOS

VEHICLE = "waiting.mean_vehicle_waiting_s"
DEMAND = "demand.mean_demand_delay_person_s"
P95 = "fairness.p95_vehicle_waiting_s"
MAX = "fairness.max_vehicle_waiting_s"
OVER = "fairness.share_over_threshold"
FLOW = "throughput.crossed_vehicles"
PEOPLE = "throughput.crossed_passengers"
AMBULANCE = "emergency.total_ambulance_waiting_s"
SAFETY = "scientific.signal_safety_violations"
CORE = (PERSON, DEMAND, VEHICLE, P95, MAX, OVER, FLOW, PEOPLE, AMBULANCE, SAFETY,
        "scientific.fairness_interventions", "scientific.approach_wait_gap_s",
        "scientific.unfinished_due_vehicles", "scientific.green_switches",
        "scientific.sumo_emergency_braking_warnings", "run.wall_clock_s")


def metric_value(record, metric):
    group, label = metric.split(".", 1)
    value = record["metrics"].get(group, {}).get(label)
    return value * 100 if value is not None and metric == OVER else value


def stats(values, *, bootstrap=1000):
    if not values:
        return {"n": 0, "mean": None, "median": None, "sd": None, "min": None, "max": None,
                "p95": None, "ci95": None}
    values = sorted(values)
    n = len(values)
    rng = random.Random(8129)
    sample = sorted(mean(rng.choices(values, k=n)) for _ in range(bootstrap)) if n > 1 and bootstrap else []
    ci = [sample[int(.025 * bootstrap)], sample[min(bootstrap - 1, int(.975 * bootstrap))]] if sample else None
    return {"n": n, "mean": mean(values), "median": median(values), "sd": stdev(values) if n > 1 else None,
            "min": values[0], "max": values[-1], "p95": quantiles(values, n=20, method="inclusive")[-1] if n > 1 else values[0],
            "ci95": ci}


def cohorts(records, controllers, *, priority_pair=False):
    wanted = set(controllers)
    groups = defaultdict(dict)
    for record in records:
        if record["status"] != "success":
            continue
        key = cohort_key(record, include_priority=not priority_pair)
        controller = record["controller_id"]
        member = (controller, record["ambulance_priority"]) if priority_pair else controller
        if key is not None and member in wanted:
            if member in groups[key]:
                raise ValueError(f"duplicate matched record {key} / {member}")
            groups[key][member] = record
    return [group for group in groups.values() if group.keys() == wanted]


def main_panel(records):
    return [r for r in records if r["ambulance_priority"] == (r["scenario_id"] == SCENARIOS[-1])]


def compare(records, controllers, metric, reference, *, bootstrap=1000):
    if reference not in controllers:
        raise ValueError("reference is outside comparison")
    matched = cohorts(records, controllers)
    valid = [group for group in matched if all(metric_value(r, metric) is not None for r in group.values())]
    field = (lambda r: (r["scenario_id"], r["ambulance_priority"], r["duration_s"]))
    expected = {field(next(iter(g.values()))) for g in valid}
    seeds = defaultdict(list)
    for group in valid:
        seeds[group[reference]["seed"]].append(group)
    seeds = {seed: groups for seed, groups in sorted(seeds.items())
             if len(groups) == len(expected) and {field(g[reference]) for g in groups} == expected}
    values = {c: {seed: mean(metric_value(g[c], metric) for g in groups)
                  for seed, groups in seeds.items()} for c in controllers}
    result = {}
    for c, values_by_seed in values.items():
        row = stats(list(values_by_seed.values()), bootstrap=bootstrap)
        differences = {seed: value - values[reference][seed] for seed, value in values_by_seed.items()}
        ref_mean = mean(values[reference].values()) if values[reference] else None
        row["difference"] = stats(list(differences.values()), bootstrap=bootstrap)
        row["improvement_pct"] = improvement(ref_mean, row["mean"], METRICS[metric][2]) if ref_mean is not None else None
        row["seeds"] = values_by_seed
        row["paired_differences"] = differences
        result[c] = row
    return {"cohorts": len(matched), "measured_cohorts": sum(map(len, seeds.values())), "rows": result}


def summarize_candidates(records, candidates):
    panel = main_panel(records)
    summaries = {}
    for candidate in candidates:
        controllers = tuple(dict.fromkeys(("density_based", "human_centric_dqn", candidate)))
        positions = {m: compare(panel, controllers, m, "human_centric_dqn", bootstrap=0) for m in CORE}
        result = {m: r["rows"][candidate]["mean"] for m, r in positions.items()}
        controls = {m: r["rows"]["human_centric_dqn"]["mean"] for m, r in positions.items()}
        density = {m: r["rows"]["density_based"]["mean"] for m, r in positions.items()}
        count = len([r for r in panel if r["controller_id"] == candidate])
        valid = count > 0 and positions[PERSON]["measured_cohorts"] == count
        score = mean([result[PERSON], result[DEMAND]]) if valid else None
        reasons = []
        if not valid:
            reasons.append("incomplete_pairing")
        else:
            if result[SAFETY] != 0: reasons.append("signal_safety")
            if result[FLOW] < .98 * density[FLOW]: reasons.append("vehicle_throughput")
            if result[P95] > controls[P95]: reasons.append("vehicle_p95")
            if result[AMBULANCE] is None or result[AMBULANCE] > density[AMBULANCE] + 5:
                reasons.append("ambulance_wait")
            if score >= mean([controls[PERSON], controls[DEMAND]]): reasons.append("person_score")
        summaries[candidate] = {"metrics": result, "person_score": score, "eligible": not reasons,
                                "excluded_for": reasons, "complete_pairs": positions[PERSON]["measured_cohorts"]}
    return summaries


def priority_summary(records, controller, metric, *, bootstrap=1000):
    rows = [r for r in records if r["scenario_id"] == SCENARIOS[-1]]
    on, off = (controller, True), (controller, False)
    paired = cohorts(rows, (on, off), priority_pair=True)
    measured = [(metric_value(pair[on], metric), metric_value(pair[off], metric)) for pair in paired]
    measured = [(a, b) for a, b in measured if a is not None and b is not None]
    on_values = [a for a, _ in measured]
    off_values = [b for _, b in measured]
    return {"on": stats(on_values, bootstrap=bootstrap), "off": stats(off_values, bootstrap=bootstrap),
            "difference": stats([a - b for a, b in measured], bootstrap=bootstrap),
            "improvement_pct": improvement(mean(off_values), mean(on_values), METRICS[metric][2])
            if measured else None}
