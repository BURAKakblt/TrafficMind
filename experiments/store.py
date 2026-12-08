"""Append-only JSON Lines store plus CSV export for one experiment group.

Layout of ``experiments/results/<group_id>/`` (git-ignored)::

    runs.jsonl            one full JSON record per experiment attempt
    results.csv           latest attempt per experiment, metrics flattened
    summary.json/.csv     statistics (see experiments.statistics)
    experiment_notes.md   parameters, results and limitations
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Iterable

from simulation.metrics.report import flatten

RESULTS_ROOT = Path(__file__).resolve().parent / "results"

IDENTITY_COLUMNS = (
    "experiment_id", "run_uid", "group_id", "status", "started_at", "finished_at",
    "scenario_id", "controller_id", "ambulance_priority", "seed", "training_seed", "duration_s",
    "demand_fingerprint", "route_file_sha256", "error_type", "error_message",
    "environment.python", "environment.sumo", "environment.git.commit", "environment.git.dirty",
)


class ResultStore:
    def __init__(self, directory: Path) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.runs_path = self.directory / "runs.jsonl"

    def append(self, record: dict[str, Any]) -> None:
        with self.runs_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

    def records(self) -> list[dict[str, Any]]:
        if not self.runs_path.is_file():
            return []
        with self.runs_path.open(encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]

    def latest(self) -> list[dict[str, Any]]:
        """Most recent attempt per experiment id, in first-seen order."""

        latest: dict[str, dict[str, Any]] = {}
        for record in self.records():
            latest[record["experiment_id"]] = record
        return list(latest.values())

    def succeeded_ids(self) -> set[str]:
        return {r["experiment_id"] for r in self.latest() if r["status"] == "success"}

    def write_csv(self, records: Iterable[dict[str, Any]] | None = None) -> Path:
        rows = [csv_row(r) for r in (self.latest() if records is None else records)]
        path = self.directory / "results.csv"
        write_rows(path, rows, IDENTITY_COLUMNS)
        return path

    def write_json(self, name: str, data: Any) -> Path:
        path = self.directory / name
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
        return path


def csv_row(record: dict[str, Any]) -> dict[str, Any]:
    error = record.get("error") or {}
    row = {
        **{key: record.get(key) for key in IDENTITY_COLUMNS if "." not in key},
        "error_type": error.get("type"),
        "error_message": error.get("message"),
    }
    row.update({f"environment.{k}": v for k, v in flatten(record.get("environment") or {}).items()})
    row.update({f"metrics.{k}": v for k, v in flatten(record.get("metrics") or {}).items()})
    return row


def write_rows(path: Path, rows: list[dict[str, Any]], leading: Iterable[str] = ()) -> None:
    leading = [c for c in leading]
    others = sorted({key for row in rows for key in row} - set(leading))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=[*leading, *others], extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            # Empty cell = not measured; never written as 0.
            writer.writerow({key: "" if value is None else value for key, value in row.items()})
