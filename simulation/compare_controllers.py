"""Preliminary B05 comparison of signal controllers on identical demand.

Every controller of a scenario runs on the same generated route file, seed
and duration.  This is a quick, single-seed check only; the full experiment
and metric framework is planned for B07.

    .venv/bin/python -m simulation.compare_controllers --scenarios balanced_traffic --duration 300
"""

from __future__ import annotations

import argparse
import json
from typing import Sequence

from simulation.controllers.registry import controller_ids, create_controller
from simulation.controllers.runner import SUMO_PROGRAM, RunMetrics, run_controlled
from simulation.scenarios import build_settings, get_scenario, materialize


DEFAULT_SCENARIOS = ("balanced_traffic", "unbalanced_traffic", "rush_hour")
COLUMNS = (
    ("controller", "controller"),
    ("planned", "planned_vehicles"),
    ("departed", "departed_vehicles"),
    ("arrived", "arrived_vehicles"),
    ("not_departed", "not_departed_vehicles"),
    ("blocked", "pending_vehicles"),
    ("not_due", "not_yet_due_vehicles"),
    ("max_pend", "max_pending_vehicles"),
    ("wait_person_s", "total_waiting_person_seconds"),
    ("mean_queue", "mean_queue_vehicles"),
    ("max_queue", "max_queue_vehicles"),
    ("max_queue_m", "max_queue_length_m"),
    ("max_wait_s", "max_waiting_time_s"),
    ("switches", "green_switches"),
)


def compare(scenario_id: str, duration: float, seed: int, controllers: Sequence[str]) -> list[RunMetrics]:
    scenario = get_scenario(scenario_id).with_overrides(duration_s=duration, seed=seed)
    planned = sum(materialize(scenario).vehicles_by_type.values())
    settings = build_settings(scenario)
    return [
        run_controlled(
            settings, duration, None if cid == SUMO_PROGRAM else create_controller(cid), planned_vehicles=planned
        )
        for cid in controllers
    ]


def format_table(scenario_id: str, rows: list[RunMetrics]) -> str:
    header = [label for label, _ in COLUMNS]
    body = [[str(getattr(row, attr)) for _, attr in COLUMNS] for row in rows]
    widths = [max(len(cell) for cell in column) for column in zip(header, *body)]
    line = lambda cells: "  ".join(cell.rjust(width) for cell, width in zip(cells, widths))
    return "\n".join([f"[{scenario_id}]", line(header), *map(line, body)])


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenarios", nargs="+", default=list(DEFAULT_SCENARIOS))
    parser.add_argument("--controllers", nargs="+", default=list(controller_ids()),
                        choices=[*controller_ids(), SUMO_PROGRAM])
    parser.add_argument("--duration", type=float, default=300.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--json", action="store_true", help="print full metrics as JSON")
    args = parser.parse_args(argv)

    results = {sid: compare(sid, args.duration, args.seed, args.controllers) for sid in args.scenarios}
    if args.json:
        print(json.dumps({sid: [m.to_dict() for m in rows] for sid, rows in results.items()}, ensure_ascii=False, indent=2))
    else:
        print(f"Preliminary comparison (single seed={args.seed}, {args.duration:g}s); final evaluation in B07.")
        for sid, rows in results.items():
            print()
            print(format_table(sid, rows))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
