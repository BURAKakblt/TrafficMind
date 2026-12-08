"""Run a grid of experiments (scenarios x controllers x seeds) and record them.

    .venv/bin/python -m experiments.run_experiments \\
        --scenarios balanced_traffic unbalanced_traffic public_transport_heavy \\
        --controllers fixed_time density_based --seeds 42 43 44 45 46 --duration 300

Every run executes in its own process with a timeout; a failed run is
recorded and the grid continues.  Passing an existing ``--group`` appends to
it and skips experiments that already succeeded, so a large grid can be run
in several smaller invocations.  Results go to experiments/results/<group>/.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Sequence

from experiments import notes, provenance, statistics
from experiments.execution import SUCCESS, build_record, run_isolated
from experiments.spec import ExperimentSpec, expand_grid
from experiments.store import RESULTS_ROOT, ResultStore, write_rows
from simulation.metrics.definitions import DEFAULT_WAITING_THRESHOLD_S


PRIORITY_MODES = {"off": (False,), "on": (True,), "both": (False, True)}


def _update_group_info(store: ResultStore, group_id: str, command: str | None) -> dict[str, Any]:
    path = store.directory / "group.json"
    info = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {
        "group_id": group_id, "created_at": datetime.now().astimezone().isoformat(timespec="seconds"), "invocations": [],
    }
    if command:
        info["invocations"].append({"at": datetime.now().astimezone().isoformat(timespec="seconds"), "command": command})
    store.write_json("group.json", info)
    return info


def write_outputs(store: ResultStore, info: dict[str, Any], reference: str = "fixed_time") -> dict[str, Any]:
    """Rebuild results.csv, summary.json/.csv and experiment_notes.md."""

    records = store.latest()
    summary = statistics.summarize(records, reference)
    store.write_csv(records)
    store.write_json("summary.json", summary)
    rows = statistics.summary_rows(summary)
    write_rows(store.directory / "summary.csv", rows, list(rows[0]) if rows else ())
    (store.directory / "experiment_notes.md").write_text(notes.render(info, records, summary), encoding="utf-8")
    return summary


def run_grid(
    specs: Sequence[ExperimentSpec],
    store: ResultStore,
    group_id: str,
    runner: Callable[[ExperimentSpec], tuple[str, dict[str, Any]]],
    resume: bool = True,
    log: Callable[[str], None] = print,
) -> list[dict[str, Any]]:
    environment = provenance.collect()
    done = store.succeeded_ids() if resume else set()
    records = []
    for index, spec in enumerate(specs, 1):
        if spec.experiment_id in done:
            log(f"[{index}/{len(specs)}] skip {spec.experiment_id} (already succeeded)")
            continue
        record = build_record(spec, group_id, environment, runner)
        store.append(record)
        records.append(record)
        detail = "" if record["status"] == SUCCESS else f" ({record['error']['type']}: {record['error']['message']})"
        log(f"[{index}/{len(specs)}] {record['status']} {spec.experiment_id}{detail}")
    return records


def _controller_params(items: Sequence[str]) -> dict[str, dict[str, str]]:
    params: dict[str, dict[str, str]] = {}
    for item in items:
        controller, sep, assignment = item.partition(":")
        key, eq, value = assignment.partition("=")
        if not (sep and eq and controller and key):
            raise ValueError(f"expected CONTROLLER:KEY=VALUE, got {item!r}")
        params.setdefault(controller, {})[key] = value
    return params


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--scenarios", nargs="+", required=False, default=[])
    parser.add_argument("--controllers", nargs="+", default=["fixed_time", "density_based"])
    parser.add_argument("--seeds", nargs="+", type=int, default=[42])
    parser.add_argument("--duration", type=float, default=300.0)
    parser.add_argument("--ambulance-priority", choices=tuple(PRIORITY_MODES), default="off",
                        help="run with ambulance priority off, on, or both")
    parser.add_argument("--waiting-threshold", type=float, default=DEFAULT_WAITING_THRESHOLD_S,
                        help="fairness threshold in seconds (simulation assumption, default 90)")
    parser.add_argument("--group", help="group id (default: timestamp); an existing group is extended")
    parser.add_argument("--output-root", type=Path, default=RESULTS_ROOT)
    parser.add_argument("--timeout", type=float, default=120.0, help="per-run timeout in seconds")
    parser.add_argument("--reference", default="fixed_time", help="controller for paired comparisons")
    parser.add_argument("--controller-param", action="append", default=[], metavar="CONTROLLER:KEY=VALUE",
                        help="parameter for one controller, e.g. standard_dqn:model_dir=models/standard_dqn/run1")
    parser.add_argument("--controller-module", action="append", default=[], metavar="MODULE",
                        help="module that registers extra controllers (also loaded in the run processes)")
    parser.add_argument("--training-seed", type=int,
                        help="agent training seed recorded with the runs (traffic seeds come from --seeds)")
    parser.add_argument("--no-resume", action="store_true", help="rerun experiments that already succeeded")
    parser.add_argument("--summarize-only", action="store_true", help="only rebuild the summary files")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.summarize_only and not args.scenarios:
        parser.error("--scenarios is required unless --summarize-only is given")
    if args.summarize_only and not args.group:
        parser.error("--summarize-only needs --group")
    if args.timeout <= 0 or args.duration <= 0 or args.waiting_threshold <= 0:
        parser.error("--timeout, --duration and --waiting-threshold must be > 0")

    if args.controller_module:
        # Child processes inherit the environment and load the same modules.
        from simulation.controllers.registry import PLUGIN_ENV, load_plugins

        existing = [m for m in os.environ.get(PLUGIN_ENV, "").split(",") if m]
        os.environ[PLUGIN_ENV] = ",".join(dict.fromkeys([*existing, *args.controller_module]))
        load_plugins(",".join(args.controller_module))

    group_id = args.group or datetime.now().strftime("%Y%m%d-%H%M%S")
    store = ResultStore(args.output_root / group_id)
    command = None if args.summarize_only else shlex.join(
        [".venv/bin/python", "-m", "experiments.run_experiments", *(sys.argv[1:] if argv is None else argv)]
    )
    info = _update_group_info(store, group_id, command)

    if not args.summarize_only:
        try:
            params = _controller_params(args.controller_param)
        except ValueError as exc:
            parser.error(str(exc))
        specs = expand_grid(args.scenarios, args.controllers, args.seeds, args.duration,
                            PRIORITY_MODES[args.ambulance_priority], args.waiting_threshold,
                            params, args.training_seed)
        run_grid(specs, store, group_id, lambda spec: run_isolated(spec, args.timeout), resume=not args.no_resume)

    summary = write_outputs(store, info, args.reference)
    failed = len(summary["failed"])
    print(f"group {group_id}: {sum(g['n_success'] for g in summary['groups'])} successful, {failed} failed -> {store.directory}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
