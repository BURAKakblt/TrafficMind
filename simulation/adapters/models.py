"""Typed, JSON-ready state models exposed by the TraCI adapter.

These dataclasses are the contract between the SUMO layer and its consumers
(FastAPI, React and RL code in later stages).  They hold plain Python values
only, so ``to_dict`` output can be passed straight to ``json.dumps``.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import Any


class SerializableMixin:
    """Shared ``to_dict``/``to_json`` helpers for dataclass models."""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)  # type: ignore[call-overload]

    def to_json(self, **kwargs: Any) -> str:
        kwargs.setdefault("ensure_ascii", False)
        return json.dumps(self.to_dict(), **kwargs)


class PhaseKind(StrEnum):
    GREEN = "green"
    YELLOW = "yellow"
    ALL_RED = "all_red"


class ControlMode(StrEnum):
    # SUMO's static program drives the lights (B02 behaviour).
    SUMO_PROGRAM = "sumo_program"
    # SafeSignalController owns the lights and enforces the safety rules.
    MANAGED = "managed"


@dataclass(frozen=True)
class VehicleState(SerializableMixin):
    vehicle_id: str
    vehicle_type: str
    vehicle_class: str
    passengers: int
    x: float
    y: float
    heading_deg: float
    speed_mps: float
    waiting_time_s: float
    road_id: str
    lane_id: str
    # Approach name (e.g. "north") while on an incoming edge, otherwise None.
    approach: str | None
    # Distance of the vehicle front from the start of its lane.
    lane_position_m: float = 0.0
    # Actual minus planned departure (insertion delay), from SUMO.
    depart_delay_s: float | None = None
    # CO2 emitted during the last step, in mg/s (SUMO's unit).
    co2_mg_s: float | None = None


@dataclass(frozen=True)
class ApproachState(SerializableMixin):
    approach: str
    vehicle_count: int
    passenger_count: int
    queue_vehicles: int
    queue_length_m: float
    max_waiting_time_s: float
    waiting_person_seconds: float


class AmbulanceStage(StrEnum):
    APPROACHING = "approaching"  # on an incoming edge
    IN_JUNCTION = "in_junction"  # on a junction-internal lane
    EXITING = "exiting"  # on an outgoing edge, junction already crossed
    ELSEWHERE = "elsewhere"  # any other edge (e.g. feeders)


@dataclass(frozen=True)
class AmbulanceState(SerializableMixin):
    vehicle_id: str
    approach: str | None
    road_id: str
    distance_to_stop_line_m: float | None
    speed_mps: float
    waiting_time_s: float
    stage: AmbulanceStage = AmbulanceStage.ELSEWHERE
    # Exit direction taken from the vehicle's route (e.g. "south").
    exit_approach: str | None = None
    # Straight-line distance from the vehicle front to the junction centre.
    distance_to_junction_m: float | None = None
    lane_position_m: float = 0.0


@dataclass(frozen=True)
class SignalState(SerializableMixin):
    tls_id: str
    mode: ControlMode
    kind: PhaseKind
    # Program index/name of the active phase.  During a managed transition
    # these describe the green phase being left.
    phase_index: int
    phase_name: str
    state: str
    elapsed_s: float
    duration_s: float | None
    # Managed mode only: green phase the current transition leads to and the
    # request still waiting for the minimum green time.
    target_phase_index: int | None = None
    pending_phase_index: int | None = None


@dataclass(frozen=True)
class ThroughputState(SerializableMixin):
    vehicles_total: int
    passengers_total: int
    vehicles_last_step: int
    passengers_last_step: int
    vehicles_by_approach: dict[str, int] = field(default_factory=dict)
    passengers_by_approach: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class IntersectionState(SerializableMixin):
    tls_id: str
    approaches: dict[str, ApproachState]
    max_waiting_time_s: float
    signal: SignalState
    ambulance_present: bool
    ambulance_approaches: list[str]
    ambulances: list[AmbulanceState]
    throughput: ThroughputState


@dataclass(frozen=True)
class SimulationSnapshot(SerializableMixin):
    time_s: float
    step: int
    seed: int
    departed_vehicles: int
    arrived_vehicles: int
    active_vehicles: int
    vehicles: list[VehicleState]
    intersection: IntersectionState
    # Vehicles whose depart time has passed but that SUMO could not insert
    # yet because the entry lane is full.
    pending_vehicles: int = 0
    pending_vehicle_ids: tuple[str, ...] = ()
