"""JSON-ready metric report produced by :class:`MetricsCollector`.

``None`` always means "not measurable in this run" (e.g. no vehicle entered,
or no planned demand was supplied); it is never a stand-in for zero.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from simulation.adapters.models import SerializableMixin


@dataclass(frozen=True)
class RunInfo(SerializableMixin):
    simulated_s: float
    steps: int
    step_length_s: float | None
    wall_clock_s: float | None


@dataclass(frozen=True)
class DemandMetrics(SerializableMixin):
    planned_vehicles: int | None
    planned_passengers: int | None
    departed_vehicles: int
    # Due = departed or waiting for insertion at the end of the run.
    due_vehicles: int
    not_departed_vehicles: int | None
    blocked_at_end_vehicles: int
    max_blocked_vehicles: int
    not_yet_due_vehicles: int | None
    # Insertion delay (outside the network), kept apart from road waiting.
    insertion_delay_vehicle_s: float | None
    insertion_delay_person_s: float | None
    mean_insertion_delay_s: float | None
    blocked_vehicle_seconds: float
    # Demand-based delay: insertion delay + road waiting, per due vehicle/person.
    mean_demand_delay_vehicle_s: float | None
    mean_demand_delay_person_s: float | None
    blocked_at_end_passengers: int | None = None


@dataclass(frozen=True)
class WaitingMetrics(SerializableMixin):
    # Population: every vehicle that entered the network during the run
    # (completed and still active), with waiting accumulated until the end.
    population_vehicles: int
    population_passengers: int
    total_vehicle_waiting_s: float
    mean_vehicle_waiting_s: float | None
    total_person_waiting_s: float
    mean_person_waiting_s: float | None
    mean_vehicle_waiting_completed_s: float | None
    non_emergency_vehicle_waiting_s: float
    non_emergency_person_waiting_s: float
    # SUMO's instantaneous waiting time (current standstill only).
    max_consecutive_waiting_s: float | None


@dataclass(frozen=True)
class FairnessMetrics(SerializableMixin):
    max_vehicle_waiting_s: float | None
    p95_vehicle_waiting_s: float | None
    waiting_threshold_s: float
    vehicles_over_threshold: int
    share_over_threshold: float | None
    mean_vehicle_waiting_by_approach: dict[str, float | None] = field(default_factory=dict)


@dataclass(frozen=True)
class ApproachMetrics(SerializableMixin):
    vehicles: int
    passengers: int
    mean_vehicle_waiting_s: float | None
    mean_person_waiting_s: float | None
    total_person_waiting_s: float
    max_vehicle_waiting_s: float | None
    max_consecutive_waiting_s: float
    mean_queue_vehicles: float | None
    max_queue_vehicles: int
    mean_queue_length_m: float | None
    max_queue_length_m: float


@dataclass(frozen=True)
class QueueMetrics(SerializableMixin):
    mean_queue_vehicles: float | None
    max_queue_vehicles: int
    max_queue_length_m: float


@dataclass(frozen=True)
class ThroughputMetrics(SerializableMixin):
    crossed_vehicles: int
    crossed_passengers: int
    completed_vehicles: int
    completed_passengers: int
    active_vehicles_at_end: int
    active_passengers_at_end: int
    crossed_vehicles_by_approach: dict[str, int] = field(default_factory=dict)
    crossed_passengers_by_approach: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class EmissionMetrics(SerializableMixin):
    co2_g: float | None
    note: str


@dataclass(frozen=True)
class EmergencyMetrics(SerializableMixin):
    ambulances_seen: int
    ambulances_cleared: int
    total_ambulance_waiting_s: float | None
    max_ambulance_waiting_s: float | None
    mean_ambulance_crossing_s: float | None
    total_priority_active_s: float | None


@dataclass(frozen=True)
class MetricsReport(SerializableMixin):
    run: RunInfo
    demand: DemandMetrics
    waiting: WaitingMetrics
    fairness: FairnessMetrics
    queue: QueueMetrics
    throughput: ThroughputMetrics
    emissions: EmissionMetrics
    emergency: EmergencyMetrics
    approaches: dict[str, ApproachMetrics] = field(default_factory=dict)

    def flat(self) -> dict[str, Any]:
        return flatten(self.to_dict())


def flatten(data: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    """Dotted keys for CSV columns: {"waiting": {"x": 1}} -> {"waiting.x": 1}."""

    flat: dict[str, Any] = {}
    for key, value in data.items():
        name = f"{prefix}{key}"
        if isinstance(value, dict):
            flat.update(flatten(value, f"{name}."))
        elif isinstance(value, Enum):
            flat[name] = value.value
        elif isinstance(value, (list, tuple)):
            flat[name] = ";".join(map(str, value))
        else:
            flat[name] = value
    return flat
