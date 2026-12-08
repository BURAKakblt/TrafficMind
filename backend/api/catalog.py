from __future__ import annotations

from fastapi import APIRouter

from backend.schemas.catalog import ControllerList, ScenarioDetail, ScenarioList
from backend.services import catalog

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/scenarios", response_model=ScenarioList)
def scenarios() -> ScenarioList:
    return ScenarioList(scenarios=catalog.list_scenarios())


@router.get("/scenarios/{scenario_id}", response_model=ScenarioDetail,
            responses={404: {"description": "unknown scenario"}})
def scenario(scenario_id: str) -> ScenarioDetail:
    return catalog.scenario_detail(scenario_id)


@router.get("/controllers", response_model=ControllerList)
def controllers() -> ControllerList:
    """All control modes, including unavailable ones with the reason."""
    return ControllerList(controllers=catalog.list_controllers())
