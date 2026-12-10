"""Simulation control requests, status and live frame models."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SimulationState(StrEnum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    STOPPED = "stopped"
    COMPLETED = "completed"
    ERROR = "error"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PassengerAssumptionsModel(StrictModel):
    """People per vehicle type (simulation assumption)."""

    car: int = Field(1, ge=1, le=10)
    bus: int = Field(40, ge=1, le=200)
    ambulance: int = Field(2, ge=1, le=10)


class SimulationStartRequest(StrictModel):
    scenario_id: str = Field(..., examples=["balanced_traffic"])
    controller_id: str = Field("fixed_time", examples=["density_based"])
    seed: int | None = Field(None, ge=0, description="traffic seed; default: the scenario's")
    duration_s: float | None = Field(None, gt=0, le=86_400, description="default: the scenario's")
    speed: float = Field(1.0, ge=0.1, le=100.0, description="simulated seconds per real second")
    ambulance_priority: bool = False
    density: float | None = Field(None, gt=0, le=5.0, description="multiplier of all arrival rates")
    passengers: PassengerAssumptionsModel | None = None
    controller_params: dict[str, float | str | list[float]] = Field(
        default_factory=dict, examples=[{"max_green_s": 50}]
    )


class SpeedRequest(StrictModel):
    speed: float = Field(..., ge=0.1, le=100.0, description="simulated seconds per real second")


class ResetRequest(StrictModel):
    restart: bool = Field(False, description="start the same configuration again from t=0")


class SimulationConfig(BaseModel):
    """Resolved configuration of the current or last run."""

    scenario_id: str
    controller_id: str
    seed: int
    duration_s: float
    ambulance_priority: bool
    density: float
    passengers: PassengerAssumptionsModel
    controller_params: dict[str, Any]
    demand_fingerprint: str | None = None


class SimulationStatus(BaseModel):
    state: SimulationState
    speed: float
    time_s: float | None
    step: int | None
    duration_s: float | None
    progress: float | None = Field(None, description="time_s / duration_s, 0..1")
    config: SimulationConfig | None
    error: str | None = None
    started_at: str | None = None
    finished_at: str | None = None


# -- live frame ---------------------------------------------------------------

class VehicleFrame(BaseModel):
    id: str
    type: str
    vehicle_class: str
    x: float
    y: float
    heading_deg: float = Field(description="SUMO angle: 0 = north (+y), clockwise")
    speed_mps: float
    passengers: int
    waiting_time_s: float = Field(description="current standstill (SUMO waiting time)")
    accumulated_waiting_s: float = Field(description="B07 accumulated waiting since departure")
    road_id: str
    lane_id: str
    approach: str | None


class SignalFrame(BaseModel):
    tls_id: str
    mode: str
    kind: str = Field(description="green | yellow | all_red")
    phase_index: int
    phase_name: str
    state: str = Field(description="SUMO link state string, one character per signal link")
    elapsed_s: float
    duration_s: float | None
    target_phase_index: int | None
    pending_phase_index: int | None


class ApproachFrame(BaseModel):
    vehicle_count: int
    passenger_count: int
    queue_vehicles: int
    queue_length_m: float
    max_waiting_time_s: float


class AmbulanceFrame(BaseModel):
    id: str
    x: float | None
    y: float | None
    approach: str | None
    stage: str
    exit_approach: str | None
    distance_to_stop_line_m: float | None
    speed_mps: float
    waiting_time_s: float
    priority_active: bool


class ThroughputFrame(BaseModel):
    crossed_vehicles: int
    crossed_passengers: int
    crossed_vehicles_by_approach: dict[str, int]
    crossed_passengers_by_approach: dict[str, int]


class InstantMetrics(BaseModel):
    active_vehicles: int
    active_passengers: int
    halted_vehicles: int
    halted_passengers: int
    queue_vehicles: int
    blocked_vehicles: int


class CumulativeMetrics(BaseModel):
    departed_vehicles: int
    completed_vehicles: int
    completed_passengers: int
    vehicle_waiting_s: float
    person_waiting_s: float
    max_vehicle_waiting_s: float | None
    blocked_vehicle_seconds: float
    green_switches: int


class SimulationFrame(BaseModel):
    time_s: float
    step: int
    state: SimulationState
    speed: float
    vehicles: list[VehicleFrame]
    signal: SignalFrame
    approaches: dict[str, ApproachFrame]
    ambulances: list[AmbulanceFrame]
    priority_vehicle: str | None
    throughput: ThroughputFrame
    instant: InstantMetrics
    cumulative: CumulativeMetrics
    policy_decision: dict[str, Any] | None = None
    fairness_interventions: int = 0


class MetricsResponse(BaseModel):
    state: SimulationState
    time_s: float | None
    final: bool = Field(description="true once the run is completed or stopped")
    report: dict[str, Any] | None = Field(description="B07 MetricsReport (see docs/metrics.md); null before a run")
