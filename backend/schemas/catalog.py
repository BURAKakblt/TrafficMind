"""Scenario, controller and health models."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str
    api_version: str
    simulation_state: str
    sumo_version: str | None


class TurnRatiosModel(BaseModel):
    right: float
    straight: float
    left: float


class ApproachDemandModel(BaseModel):
    vehicles_per_hour: float
    bus_share: float
    turns: TurnRatiosModel


class AmbulanceEventModel(BaseModel):
    approach: str
    time_s: float
    turn: str


class ScenarioSummary(BaseModel):
    scenario_id: str
    title: str
    description: str
    duration_s: float
    seed: int
    density: float
    total_vehicles_per_hour: float
    ambulance_count: int


class ScenarioDetail(ScenarioSummary):
    demand: dict[str, ApproachDemandModel]
    passengers: dict[str, int]
    ambulances: list[AmbulanceEventModel]
    note: str = Field("Rates, bus shares and passenger counts are simulation assumptions.")


class ScenarioList(BaseModel):
    scenarios: list[ScenarioSummary]


class ControllerInfo(BaseModel):
    controller_id: str
    display_name: str
    description: str
    available: bool
    unavailable_reason: str | None
    parameters: dict[str, Any] = Field(description="parameter names with default values")
    model: dict[str, Any] | None = None


class ControllerList(BaseModel):
    controllers: list[ControllerInfo]
