"""Scenario and controller catalogs plus start-request validation.

Validation reuses the existing registries: ``ScenarioDefinition.with_overrides``
and ``create_controller`` raise the same errors as the CLI does.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.core.errors import ControllerUnavailableApiError, InvalidRequestError, NotFoundError
from backend.schemas.catalog import ControllerInfo, ScenarioDetail, ScenarioSummary
from backend.schemas.simulation import SimulationStartRequest
from simulation.config import PassengerAssumptions
from simulation.controllers.learned import ModelLoaderUnavailableError, ModelNotFoundError
from simulation.controllers.registry import (
    ControllerNotFoundError,
    ControllerUnavailableError,
    create_controller,
    describe_controllers,
    get_spec,
)
from simulation.scenarios import DEFAULT_REGISTRY, ScenarioDefinition, ScenarioNotFoundError, get_scenario


def _summary(scenario: ScenarioDefinition) -> dict[str, Any]:
    return {
        "scenario_id": scenario.scenario_id,
        "title": scenario.title,
        "description": scenario.description,
        "duration_s": scenario.duration_s,
        "seed": scenario.seed,
        "density": scenario.density,
        "total_vehicles_per_hour": sum(d.vehicles_per_hour for d in scenario.demand.values()) * scenario.density,
        "ambulance_count": len(scenario.ambulances),
    }


def list_scenarios() -> list[ScenarioSummary]:
    return [ScenarioSummary(**_summary(s)) for s in DEFAULT_REGISTRY.all()]


def scenario_detail(scenario_id: str) -> ScenarioDetail:
    try:
        scenario = get_scenario(scenario_id)
    except ScenarioNotFoundError as exc:
        raise NotFoundError(exc.args[0]) from None
    data = scenario.to_dict()
    return ScenarioDetail(
        **_summary(scenario), demand=data["demand"], passengers=data["passengers"], ambulances=data["ambulances"]
    )


def list_controllers() -> list[ControllerInfo]:
    return [ControllerInfo(**info) for info in describe_controllers()]


@dataclass(frozen=True)
class RunPlan:
    """A validated start request, ready for the simulation worker."""

    scenario: ScenarioDefinition
    controller_id: str
    controller_params: dict[str, Any]
    ambulance_priority: bool
    speed: float


def build_plan(request: SimulationStartRequest) -> RunPlan:
    try:
        base = get_scenario(request.scenario_id)
    except ScenarioNotFoundError as exc:
        raise InvalidRequestError(exc.args[0]) from None
    passengers = None
    if request.passengers is not None:
        passengers = PassengerAssumptions(**request.passengers.model_dump())
    try:
        scenario = base.with_overrides(
            seed=request.seed, duration_s=request.duration_s, density=request.density, passengers=passengers
        )
    except ValueError as exc:
        raise InvalidRequestError(f"invalid scenario parameters: {exc}") from None

    params = {k: ",".join(map(str, v)) if isinstance(v, list) else v for k, v in request.controller_params.items()}
    try:
        # Validates availability and parameters; the worker builds its own instance.
        create_controller(request.controller_id, params)
    except ControllerNotFoundError as exc:
        raise InvalidRequestError(exc.args[0]) from None
    except ControllerUnavailableError as exc:
        raise ControllerUnavailableApiError(str(exc)) from None
    except (ModelNotFoundError, ModelLoaderUnavailableError) as exc:
        # A registered learned controller whose model files or loader are missing.
        raise ControllerUnavailableApiError(f"controller {request.controller_id!r} cannot load its model: {exc}") from None
    except (TypeError, ValueError) as exc:
        raise InvalidRequestError(f"invalid controller parameters: {exc}") from None
    priority = request.ambulance_priority
    if "ambulance_priority" not in request.model_fields_set and get_spec(request.controller_id).probe_model is not None:
        priority = True
    return RunPlan(scenario, request.controller_id, params, priority, request.speed)
