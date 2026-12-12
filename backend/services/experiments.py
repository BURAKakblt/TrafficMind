"""Read-only access to the B07 experiment results.

Group ids come from URLs, so they are checked against a strict pattern and
the resolved directory must stay inside the results root (no ``..``,
absolute paths or symlink escapes).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from backend.core.errors import InvalidRequestError, NotFoundError
from backend.schemas.experiments import ExperimentGroupInfo, ExperimentRecord
from experiments.final_evaluation import GROUP as FINAL_GROUP, PANEL as FINAL_PANEL
from experiments.v2_release import GROUP as V2_GROUP, PANEL as V2_PANEL
from experiments.statistics import summarize
from experiments.store import RESULTS_ROOT, ResultStore

GROUP_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def _group_dir(root: Path, group_id: str) -> Path:
    if not GROUP_ID.fullmatch(group_id) or ".." in group_id:
        raise InvalidRequestError(f"invalid experiment group id {group_id!r}")
    root = root.resolve()
    if root == RESULTS_ROOT and group_id == FINAL_GROUP and (FINAL_PANEL / "summary.json").is_file():
        return FINAL_PANEL
    if root == RESULTS_ROOT and group_id == V2_GROUP and (V2_PANEL / "summary.json").is_file():
        return V2_PANEL
    directory = (root / group_id).resolve()
    if directory.parent != root:
        raise InvalidRequestError(f"invalid experiment group id {group_id!r}")
    if not (directory / "runs.jsonl").is_file():
        raise NotFoundError(f"experiment group {group_id!r} not found")
    return directory


def list_groups(root: Path) -> list[ExperimentGroupInfo]:
    groups = []
    directories = list(root.iterdir()) if root.is_dir() else []
    if root.resolve() == RESULTS_ROOT and (FINAL_PANEL / "summary.json").is_file():
        directories = [p for p in directories if p.name != FINAL_GROUP] + [FINAL_PANEL]
    if root.resolve() == RESULTS_ROOT and (V2_PANEL / "summary.json").is_file():
        directories = [p for p in directories if p.name != V2_GROUP] + [V2_PANEL]
    for directory in sorted(p for p in directories if p.is_dir() and (p / "runs.jsonl").is_file()):
        if not GROUP_ID.fullmatch(directory.name):
            continue
        records = ResultStore(directory).latest()
        info_path = directory / "group.json"
        info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.is_file() else {}
        groups.append(ExperimentGroupInfo(
            group_id=directory.name,
            created_at=info.get("created_at"),
            runs=len(records),
            successful=sum(r["status"] == "success" for r in records),
            failed=sum(r["status"] != "success" for r in records),
            scenarios=sorted({r["scenario_id"] for r in records}),
            controllers=sorted({r["controller_id"] for r in records}),
            seeds=sorted({r["seed"] for r in records}),
            has_summary=(directory / "summary.json").is_file(),
        ))
    return groups


def _filtered(root: Path, group_id: str, filters: dict[str, Any]) -> list[dict[str, Any]]:
    records = ResultStore(_group_dir(root, group_id)).latest()
    active = {k: v for k, v in filters.items() if v is not None}
    return [r for r in records if all(r.get(k) == v for k, v in active.items())]


def group_records(root: Path, group_id: str, filters: dict[str, Any]) -> tuple[list[ExperimentRecord], list[ExperimentRecord]]:
    records = [ExperimentRecord(**r) for r in _filtered(root, group_id, filters)]
    return [r for r in records if r.status == "success"], [r for r in records if r.status != "success"]


def group_summary(root: Path, group_id: str, filters: dict[str, Any], reference: str) -> dict[str, Any]:
    # Recomputed from the records so filters apply; failed runs are excluded
    # from the statistics by summarize() itself.
    return summarize(_filtered(root, group_id, filters), reference)
