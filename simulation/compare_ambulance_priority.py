"""Preliminary B06 comparison: each controller with ambulance priority off/on.

All four runs share the same generated route file, seed and duration, so the
traffic demand is identical.  Single-seed results only; the full experiment
framework is planned for B07.

    .venv/bin/python -m simulation.compare_ambulance_priority --duration 300 --seed 42
    .venv/bin/python -m simulation.compare_ambulance_priority --ambulance-approach north --ambulance-time 40
"""

from __future__ import annotations

import argparse
import json
from typing import Any, Sequence

from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.registry import controller_ids, create_controller
from simulation.controllers.runner import RunMetrics, run_controlled
from simulation.scenarios import AmbulanceEvent, build_settings, get_scenario


def run_matrix(scenario_id: str, duration: float, seed: int, ambulance: AmbulanceEvent | None) -> list[RunMetrics]:
    scenario = get_scenario(scenario_id).with_overrides(
        duration_s=duration, seed=seed, ambulances=(ambulance,) if ambulance else None
    )
    settings = build_settings(scenario)
    return [
        run_controlled(settings, duration, create_controller(cid), emergency=EmergencyPriorityConfig() if on else None)
        for cid in controller_ids()
        for on in (False, True)
    ]


def summary_row(metrics: RunMetrics) -> dict[str, Any]:
    emergency = metrics.emergency or {}
    first = (emergency.get("ambulances") or [{}])[0]
    crossing = None
    if first.get("cleared_s") is not None:
        crossing = round(first["cleared_s"] - first["first_seen_s"], 1)
    return {
        "controller": metrics.controller,
        "priority": "on" if metrics.ambulance_priority else "off",
        "amb_wait_s": emergency.get("total_ambulance_waiting_s"),
        "detected": first.get("detected_s"),
        "requested": first.get("priority_requested_s"),
        "green": first.get("green_at_s"),
        "cleared": first.get("cleared_s"),
        "crossing_s": crossing,
        "prio_active_s": emergency.get("total_priority_active_s"),
        "arrived": metrics.arrived_vehicles,
        "person_wait_s": metrics.total_waiting_person_seconds,
        "others_person_wait_s": metrics.non_emergency_waiting_person_seconds,
    }


def format_table(rows: list[dict[str, Any]]) -> str:
    header = list(rows[0])
    body = [["-" if row[key] is None else str(row[key]) for key in header] for row in rows]
    widths = [max(len(cell) for cell in column) for column in zip(header, *body)]
    line = lambda cells: "  ".join(cell.rjust(width) for cell, width in zip(cells, widths))
    return "\n".join([line(header), *map(line, body)])


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenario", default="ambulance_emergency")
    parser.add_argument("--duration", type=float, default=300.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--ambulance-approach", choices=("north", "south", "east", "west"))
    parser.add_argument("--ambulance-time", type=float)
    parser.add_argument("--ambulance-turn", choices=("right", "straight", "left"), default="straight")
    parser.add_argument("--json", action="store_true", help="print full metrics as JSON")
    args = parser.parse_args(argv)

    ambulance = None
    if args.ambulance_approach or args.ambulance_time is not None:
        if not (args.ambulance_approach and args.ambulance_time is not None):
            parser.error("--ambulance-approach and --ambulance-time go together")
        ambulance = AmbulanceEvent(args.ambulance_approach, args.ambulance_time, args.ambulance_turn)

    results = run_matrix(args.scenario, args.duration, args.seed, ambulance)
    if args.json:
        print(json.dumps([m.to_dict() for m in results], ensure_ascii=False, indent=2))
        return 0
    label = f"{ambulance.approach} t={ambulance.time_s:g}s {ambulance.turn}" if ambulance else "scenario default"
    print(f"Preliminary comparison: {args.scenario}, seed={args.seed}, {args.duration:g}s, "
          f"ambulance {label}; final evaluation in B07.")
    print(format_table([summary_row(m) for m in results]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
