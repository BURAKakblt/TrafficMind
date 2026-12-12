from __future__ import annotations

import json
from functools import lru_cache

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse

from backend.api.deps import get_settings
from backend.core.config import Settings
from backend.core.errors import InvalidRequestError, NotFoundError
from backend.schemas.experiments import ExperimentGroupDetail, ExperimentGroupList, ExperimentSummary
from backend.services import experiments
from experiments.final_analysis import METRICS, PERSON, analyze, priority_analysis
from experiments.final_evaluation import CONTROLLERS, SCENARIOS
from experiments.store import ResultStore
from experiments.v2_analysis import AMBULANCE, CORE, compare, main_panel, priority_summary

router = APIRouter(prefix="/api/experiments", tags=["experiments"])

NOT_FOUND = {404: {"description": "unknown group"}, 422: {"description": "invalid group id"}}


def _filters(scenario_id: str | None, controller_id: str | None, ambulance_priority: bool | None,
             seed: int | None) -> dict:
    return {"scenario_id": scenario_id, "controller_id": controller_id,
            "ambulance_priority": ambulance_priority, "seed": seed}


@router.get("", response_model=ExperimentGroupList)
def groups(settings: Settings = Depends(get_settings)) -> ExperimentGroupList:
    """All recorded experiment groups (empty list if there are none)."""
    return ExperimentGroupList(groups=experiments.list_groups(settings.results_root))


@router.get("/{group_id}", response_model=ExperimentGroupDetail, responses=NOT_FOUND)
def group(group_id: str, scenario_id: str | None = None, controller_id: str | None = None,
          ambulance_priority: bool | None = None, seed: int | None = Query(None, ge=0),
          settings: Settings = Depends(get_settings)) -> ExperimentGroupDetail:
    """Latest attempt per experiment; failed runs are listed separately."""
    filters = _filters(scenario_id, controller_id, ambulance_priority, seed)
    successful, failed = experiments.group_records(settings.results_root, group_id, filters)
    return ExperimentGroupDetail(group_id=group_id, filters=filters, successful=successful, failed=failed)


@router.get("/{group_id}/summary", response_model=ExperimentSummary, responses=NOT_FOUND)
def summary(group_id: str, scenario_id: str | None = None, controller_id: str | None = None,
            ambulance_priority: bool | None = None,
            seed: int | None = Query(None, ge=0),
            reference: str = Query("fixed_time", description="controller for paired comparisons"),
            settings: Settings = Depends(get_settings)) -> ExperimentSummary:
    """Multi-seed statistics and seed-paired comparison against the reference."""
    filters = _filters(scenario_id, controller_id, ambulance_priority, seed)
    return ExperimentSummary(group_id=group_id, filters={**filters, "reference": reference},
                             summary=experiments.group_summary(settings.results_root, group_id, filters, reference))


def _published(settings: Settings, group_id: str):
    directory = experiments._group_dir(settings.results_root, group_id)
    if directory != experiments.FINAL_PANEL:
        raise NotFoundError("Published scientific study not found")
    return directory


@router.get("/{group_id}/scientific", responses=NOT_FOUND)
def scientific(group_id: str, scenario_id: str = "", seed: int | None = Query(None, ge=0),
               priority: str = "main", reference: str = CONTROLLERS[0], metric: str = PERSON,
               settings: Settings = Depends(get_settings)) -> dict:
    if ((scenario_id and scenario_id not in SCENARIOS) or priority not in {"main", "on", "off", "all"}
            or reference not in CONTROLLERS or metric not in METRICS):
        raise InvalidRequestError("Unknown scientific study filter")
    records = ResultStore(_published(settings, group_id)).latest()
    selected = [r for r in records if seed is None or r["seed"] == seed]
    options = dict(scenario=scenario_id, seed=seed, priority=priority, reference=reference)
    result = analyze(records, metric, **options)
    tradeoffs = (
        PERSON, "fairness.p95_vehicle_waiting_s", "fairness.max_vehicle_waiting_s",
        "throughput.crossed_vehicles", "throughput.crossed_passengers", "scientific.fairness_interventions",
    )
    return {
        **result, "metrics": METRICS,
        "totals": {"completed": sum(r["status"] == "success" for r in records), "attempted": len(records),
                   "seeds": len({r["seed"] for r in records}), "scenarios": len({r["scenario_id"] for r in records})},
        "tradeoffs": {m: analyze(records, m, **options) for m in tradeoffs},
        "transit": analyze(records, PERSON, **{**options, "scenario": "public_transport_heavy"}),
        "ambulance": priority_analysis(selected, "emergency.total_ambulance_waiting_s")
        if scenario_id in {"", SCENARIOS[-1]} else None,
    }


@router.get("/{group_id}/download/{file}", responses=NOT_FOUND)
def download(group_id: str, file: str, settings: Settings = Depends(get_settings)) -> FileResponse:
    if group_id == experiments.V2_GROUP:
        directory = _v2_path(settings, group_id)
        if file not in {"results.csv", "runs.jsonl", "summary.csv", "summary.json", "verification.json", "pretest_lock.json"}:
            raise NotFoundError("Unknown V2 export")
        if file == "runs.jsonl":
            return FileResponse(directory / file, filename=file, media_type="application/x-ndjson")
        return FileResponse(directory / file, filename=file, media_type="text/csv" if file.endswith(".csv") else "application/json")
    files = {"results.csv", "results.json", "summary.csv", "summary.json", "algorithm_comparison.csv",
             "improvements.csv", "ambulance_comparison.csv", "configuration.json", "model_hashes.json"}
    if file not in files:
        raise NotFoundError("Unknown export")
    path = _published(settings, group_id) / file
    if not path.is_file():
        raise NotFoundError("Missing export")
    return FileResponse(path, filename=file, media_type="text/csv" if path.suffix == ".csv" else "application/json")


def _v2_path(settings: Settings, group_id: str):
    directory = experiments._group_dir(settings.results_root, group_id)
    if directory != experiments.V2_PANEL:
        raise NotFoundError("Published V2 experiment not found")
    return directory


@lru_cache(maxsize=2)
def _v2_records(directory, modified_ns):
    return ResultStore(directory).latest()


@router.get("/{group_id}/v2", responses=NOT_FOUND)
def research_v2(group_id: str, scenario_id: str = "", seed: int | None = Query(None, ge=0),
                priority: str = "main", reference: str = "human_centric_dqn", metric: str = PERSON,
                settings: Settings = Depends(get_settings)) -> dict:
    directory = _v2_path(settings, group_id)
    verification = json.loads((directory / "verification.json").read_text())
    controllers = tuple(verification["controllers"])
    if (metric not in CORE or reference not in controllers or
            priority not in {"main", "on", "off", "all"} or scenario_id not in {"", *SCENARIOS}):
        raise InvalidRequestError("Unknown V2 research filter")
    records = _v2_records(directory, (directory / "runs.jsonl").stat().st_mtime_ns)
    scoped = [r for r in records if (seed is None or r["seed"] == seed)
              and (not scenario_id or r["scenario_id"] == scenario_id)]
    rows = main_panel(scoped) if priority == "main" else [
        r for r in scoped if priority == "all" or r["ambulance_priority"] == (priority == "on")
    ]
    return {
        **compare(rows, controllers, metric, reference, bootstrap=500),
        "metrics": {key: METRICS[key] for key in CORE},
        "candidate": verification["candidate"], "candidate_qualified": verification["candidate_qualified"],
        "recommendation": verification["recommendation"],
        "attempted": len(rows), "successful": sum(r["status"] == "success" for r in rows),
        "ambulance": {c: priority_summary(scoped, c, AMBULANCE, bootstrap=0) for c in controllers}
        if scenario_id in {"", SCENARIOS[-1]} else None,
    }
