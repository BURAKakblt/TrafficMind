from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.api.deps import get_settings
from backend.core.config import Settings
from backend.schemas.experiments import ExperimentGroupDetail, ExperimentGroupList, ExperimentSummary
from backend.services import experiments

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
