"""B07 experiment result models (read-only)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ExperimentGroupInfo(BaseModel):
    group_id: str
    created_at: str | None
    runs: int
    successful: int
    failed: int
    scenarios: list[str]
    controllers: list[str]
    seeds: list[int]
    has_summary: bool


class ExperimentGroupList(BaseModel):
    groups: list[ExperimentGroupInfo]


class ExperimentRecord(BaseModel):
    experiment_id: str
    status: str
    scenario_id: str
    controller_id: str
    ambulance_priority: bool
    seed: int
    training_seed: int | None = None
    duration_s: float
    started_at: str | None
    finished_at: str | None
    demand_fingerprint: str | None
    route_file_sha256: str | None
    error: dict[str, Any] | None
    controller_parameters: dict[str, Any] | None = None
    environment: dict[str, Any] | None = None
    metrics: dict[str, Any] | None = Field(None, description="B07 report; null for failed runs")


class ExperimentGroupDetail(BaseModel):
    group_id: str
    filters: dict[str, Any]
    successful: list[ExperimentRecord]
    failed: list[ExperimentRecord]


class ExperimentSummary(BaseModel):
    group_id: str
    filters: dict[str, Any]
    summary: dict[str, Any] = Field(description="experiments.statistics.summarize output")
