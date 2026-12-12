"""Single source of truth for run metrics.

``MetricsCollector`` consumes one :class:`SimulationSnapshot` per simulation
step and builds a :class:`MetricsReport`.  It is pure Python (no TraCI), so
the formulas can be checked on small hand-made examples.  Formulas, units
and limitations are documented in docs/metrics.md.

Call order::

    collector.observe(first_snapshot, dt=0)        # state at t=0
    for every step: collector.observe(snapshot, dt=step_length_s)
    report = collector.report(final_snapshot, emergency=..., wall_clock_s=...)

Waiting is integrated per step: a vehicle below the halting speed after a
step adds ``dt`` to its own accumulated waiting (and ``passengers * dt`` to
person waiting).  SUMO's ``getWaitingTime`` is cumulative within a standstill,
so summing it per step would count the same waiting repeatedly; it is only
used for the separate "max consecutive waiting" value.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from typing import Any, Iterable, Mapping, Sequence

from simulation.adapters.models import SimulationSnapshot
from simulation.metrics.definitions import (
    DEFAULT_WAITING_THRESHOLD_S,
    MG_PER_G,
    is_halting,
    percentile,
    rounded,
    safe_div,
)
from simulation.metrics.report import (
    ApproachMetrics,
    DemandMetrics,
    EmergencyMetrics,
    EmissionMetrics,
    FairnessMetrics,
    MetricsReport,
    QueueMetrics,
    RunInfo,
    ThroughputMetrics,
    WaitingMetrics,
)

EMERGENCY_CLASS = "emergency"
CO2_NOTE = "SUMO estimate with the default emission class of each vType (not calibrated)"


@dataclass(frozen=True)
class MetricsConfig:
    waiting_threshold_s: float = DEFAULT_WAITING_THRESHOLD_S

    def __post_init__(self) -> None:
        if (isinstance(self.waiting_threshold_s, bool) or not isfinite(self.waiting_threshold_s)
                or self.waiting_threshold_s <= 0):
            raise ValueError(f"waiting_threshold_s must be finite and > 0: {self.waiting_threshold_s}")


@dataclass(frozen=True)
class RunningTotals:
    """Cumulative counters at one moment of a run (units as in the report)."""

    simulated_s: float
    vehicle_waiting_s: float
    person_waiting_s: float
    completed_vehicles: int
    completed_passengers: int
    inserted_depart_delay_s: float
    blocked_vehicle_seconds: float
    # None without planned demand (passengers of blocked vehicles unknown).
    blocked_person_seconds: float | None
    # Among vehicles currently in the network / among all vehicles seen.
    max_active_vehicle_waiting_s: float | None
    max_vehicle_waiting_s: float | None
    excess_waiting_integral_s2: float = 0.0


@dataclass(frozen=True)
class PlannedVehicle:
    """One vehicle of the planned demand (from the generated route file)."""

    vehicle_id: str
    depart_s: float
    passengers: int


@dataclass
class _Track:
    passengers: int
    vehicle_class: str
    origin: str | None
    waiting_s: float = 0.0
    depart_delay_s: float | None = None
    completed: bool = False


@dataclass
class _ApproachAccumulator:
    queue_vehicle_s: float = 0.0
    queue_length_m_s: float = 0.0
    max_queue_vehicles: int = 0
    max_queue_length_m: float = 0.0
    max_consecutive_waiting_s: float = 0.0


@dataclass
class MetricsCollector:
    approaches: Sequence[str]
    config: MetricsConfig = field(default_factory=MetricsConfig)
    planned: Sequence[PlannedVehicle] | None = None

    def __post_init__(self) -> None:
        self._planned: dict[str, PlannedVehicle] | None = (
            None if self.planned is None else {v.vehicle_id: v for v in self.planned}
        )
        self._tracks: dict[str, _Track] = {}
        self._present: set[str] = set()
        self._per_approach = {name: _ApproachAccumulator() for name in self.approaches}
        self._steps = 0
        self._simulated_s = 0.0
        self._last_dt: float | None = None
        self._queue_vehicle_s = 0.0
        self._max_queue = 0
        self._blocked_vehicle_s = 0.0
        self._max_blocked = 0
        self._co2_g: float | None = 0.0
        self._completed_vehicles = 0
        self._completed_passengers = 0
        # Running totals, identical to the report's sums over vehicles; used
        # for per-interval differences (e.g. RL reward signals).
        self._vehicle_wait_total = 0.0
        self._person_wait_total = 0.0
        self._excess_waiting_integral = 0.0
        self._inserted_delay_total = 0.0
        self._blocked_person_s: float | None = 0.0 if self._planned is not None else None

    # -- per step -----------------------------------------------------------

    def observe(self, snapshot: SimulationSnapshot, dt: float) -> None:
        if dt < 0:
            raise ValueError("dt must be >= 0")
        current: set[str] = set()
        for vehicle in snapshot.vehicles:
            current.add(vehicle.vehicle_id)
            track = self._tracks.get(vehicle.vehicle_id)
            if track is None:
                track = self._tracks[vehicle.vehicle_id] = _Track(
                    vehicle.passengers, vehicle.vehicle_class, vehicle.approach
                )
            if track.origin is None and vehicle.approach is not None:
                track.origin = vehicle.approach
            if track.depart_delay_s is None and vehicle.depart_delay_s is not None:
                track.depart_delay_s = vehicle.depart_delay_s
                self._inserted_delay_total += vehicle.depart_delay_s
            if dt > 0:
                if is_halting(vehicle.speed_mps):
                    track.waiting_s += dt
                    self._vehicle_wait_total += dt
                    self._person_wait_total += dt * track.passengers
                    if track.waiting_s > self.config.waiting_threshold_s:
                        self._excess_waiting_integral += dt * (track.waiting_s - self.config.waiting_threshold_s)
                if self._co2_g is not None:
                    if vehicle.co2_mg_s is None:
                        self._co2_g = None  # one missing value makes the total unknown
                    else:
                        self._co2_g += vehicle.co2_mg_s * dt / MG_PER_G

        for vehicle_id in self._present - current:
            # Left the network: with teleporting disabled this means arrival.
            track = self._tracks[vehicle_id]
            track.completed = True
            self._completed_vehicles += 1
            self._completed_passengers += track.passengers
        self._present = current

        if dt == 0:
            return
        self._steps += 1
        self._simulated_s += dt
        self._last_dt = dt
        self._blocked_vehicle_s += len(snapshot.pending_vehicle_ids) * dt
        if self._blocked_person_s is not None and self._planned is not None:
            try:
                passengers = sum(self._planned[i].passengers for i in snapshot.pending_vehicle_ids)
            except KeyError:
                self._blocked_person_s = None
            else:
                self._blocked_person_s += dt * passengers
        self._max_blocked = max(self._max_blocked, len(snapshot.pending_vehicle_ids))

        total_queue = 0
        for name, state in snapshot.intersection.approaches.items():
            acc = self._per_approach.setdefault(name, _ApproachAccumulator())
            total_queue += state.queue_vehicles
            acc.queue_vehicle_s += state.queue_vehicles * dt
            acc.queue_length_m_s += state.queue_length_m * dt
            acc.max_queue_vehicles = max(acc.max_queue_vehicles, state.queue_vehicles)
            acc.max_queue_length_m = max(acc.max_queue_length_m, state.queue_length_m)
            acc.max_consecutive_waiting_s = max(acc.max_consecutive_waiting_s, state.max_waiting_time_s)
        self._queue_vehicle_s += total_queue * dt
        self._max_queue = max(self._max_queue, total_queue)

    # -- running state (no finalisation) -------------------------------------

    def waiting_of(self, vehicle_id: str) -> float:
        """Accumulated waiting of one vehicle so far (0 if never seen)."""

        track = self._tracks.get(vehicle_id)
        return 0.0 if track is None else track.waiting_s

    def totals(self) -> RunningTotals:
        """Cumulative values so far; differences between two calls give
        per-interval changes with the same formulas as the final report."""

        active_waits = [self._tracks[i].waiting_s for i in self._present]
        return RunningTotals(
            simulated_s=self._simulated_s,
            vehicle_waiting_s=self._vehicle_wait_total,
            person_waiting_s=self._person_wait_total,
            completed_vehicles=self._completed_vehicles,
            completed_passengers=self._completed_passengers,
            inserted_depart_delay_s=self._inserted_delay_total,
            blocked_vehicle_seconds=self._blocked_vehicle_s,
            blocked_person_seconds=self._blocked_person_s,
            max_active_vehicle_waiting_s=max(active_waits) if active_waits else None,
            max_vehicle_waiting_s=max((t.waiting_s for t in self._tracks.values()), default=None),
            excess_waiting_integral_s2=self._excess_waiting_integral,
        )

    # -- report -------------------------------------------------------------

    def report(
        self,
        final: SimulationSnapshot,
        emergency: Mapping[str, Any] | None = None,
        wall_clock_s: float | None = None,
    ) -> MetricsReport:
        tracks = list(self._tracks.values())
        waits = [t.waiting_s for t in tracks]
        vehicle_wait = sum(waits)
        person_wait = sum(t.waiting_s * t.passengers for t in tracks)
        passengers = sum(t.passengers for t in tracks)
        others = [t for t in tracks if t.vehicle_class != EMERGENCY_CLASS]
        completed = [t.waiting_s for t in tracks if t.completed]
        threshold = self.config.waiting_threshold_s
        over = sum(w > threshold for w in waits)

        approaches = {name: self._approach(name) for name in self._per_approach}
        if any(t.origin is None for t in tracks):
            approaches["unknown"] = self._approach(None)

        throughput = final.intersection.throughput
        return MetricsReport(
            run=RunInfo(rounded(self._simulated_s), self._steps, self._last_dt, rounded(wall_clock_s)),
            demand=self._demand(final, tracks, vehicle_wait, person_wait),
            waiting=WaitingMetrics(
                population_vehicles=len(tracks),
                population_passengers=passengers,
                total_vehicle_waiting_s=rounded(vehicle_wait),
                mean_vehicle_waiting_s=rounded(safe_div(vehicle_wait, len(tracks))),
                total_person_waiting_s=rounded(person_wait),
                mean_person_waiting_s=rounded(safe_div(person_wait, passengers)),
                mean_vehicle_waiting_completed_s=rounded(safe_div(sum(completed), len(completed))),
                non_emergency_vehicle_waiting_s=rounded(sum(t.waiting_s for t in others)),
                non_emergency_person_waiting_s=rounded(sum(t.waiting_s * t.passengers for t in others)),
                max_consecutive_waiting_s=(
                    max(a.max_consecutive_waiting_s for a in self._per_approach.values())
                    if self._per_approach else None
                ),
            ),
            fairness=FairnessMetrics(
                max_vehicle_waiting_s=rounded(max(waits)) if waits else None,
                p95_vehicle_waiting_s=rounded(percentile(waits, 95)),
                waiting_threshold_s=threshold,
                vehicles_over_threshold=over,
                share_over_threshold=rounded(safe_div(over, len(tracks)), 4),
                mean_vehicle_waiting_by_approach={
                    name: a.mean_vehicle_waiting_s for name, a in approaches.items()
                },
            ),
            queue=QueueMetrics(
                mean_queue_vehicles=rounded(safe_div(self._queue_vehicle_s, self._simulated_s)),
                max_queue_vehicles=self._max_queue,
                max_queue_length_m=round(max((a.max_queue_length_m for a in self._per_approach.values()), default=0.0), 2),
            ),
            throughput=ThroughputMetrics(
                crossed_vehicles=throughput.vehicles_total,
                crossed_passengers=throughput.passengers_total,
                completed_vehicles=self._completed_vehicles,
                completed_passengers=self._completed_passengers,
                active_vehicles_at_end=len(final.vehicles),
                active_passengers_at_end=sum(v.passengers for v in final.vehicles),
                crossed_vehicles_by_approach=dict(throughput.vehicles_by_approach),
                crossed_passengers_by_approach=dict(throughput.passengers_by_approach),
            ),
            emissions=EmissionMetrics(rounded(self._co2_g), CO2_NOTE),
            emergency=self._emergency(emergency),
            approaches=approaches,
        )

    def _approach(self, name: str | None) -> ApproachMetrics:
        tracks = [t for t in self._tracks.values() if t.origin == name]
        waits = [t.waiting_s for t in tracks]
        passengers = sum(t.passengers for t in tracks)
        person_wait = sum(t.waiting_s * t.passengers for t in tracks)
        acc = self._per_approach.get(name or "", _ApproachAccumulator())
        return ApproachMetrics(
            vehicles=len(tracks),
            passengers=passengers,
            mean_vehicle_waiting_s=rounded(safe_div(sum(waits), len(tracks))),
            mean_person_waiting_s=rounded(safe_div(person_wait, passengers)),
            total_person_waiting_s=rounded(person_wait),
            max_vehicle_waiting_s=rounded(max(waits)) if waits else None,
            max_consecutive_waiting_s=acc.max_consecutive_waiting_s,
            mean_queue_vehicles=rounded(safe_div(acc.queue_vehicle_s, self._simulated_s)),
            max_queue_vehicles=acc.max_queue_vehicles,
            mean_queue_length_m=rounded(safe_div(acc.queue_length_m_s, self._simulated_s), 2),
            max_queue_length_m=round(acc.max_queue_length_m, 2),
        )

    def _demand(self, final: SimulationSnapshot, tracks: list[_Track], vehicle_wait: float, person_wait: float) -> DemandMetrics:
        blocked_ids = final.pending_vehicle_ids
        due = final.departed_vehicles + len(blocked_ids)
        delays = [t.depart_delay_s for t in tracks]
        inserted_vehicle = None if any(d is None for d in delays) else sum(delays)  # type: ignore[arg-type]
        inserted_person = (
            None if inserted_vehicle is None
            else sum(t.depart_delay_s * t.passengers for t in tracks)  # type: ignore[operator]
        )

        planned_vehicles = planned_passengers = not_departed = not_yet_due = None
        insertion_vehicle = insertion_person = None
        due_passengers: int | None = None
        blocked_passengers: int | None = 0 if not blocked_ids else None
        if self._planned is not None:
            planned_vehicles = len(self._planned)
            planned_passengers = sum(v.passengers for v in self._planned.values())
            not_departed = planned_vehicles - final.departed_vehicles
            not_yet_due = not_departed - len(blocked_ids)
            blocked = [self._planned[i] for i in blocked_ids if i in self._planned]
            if len(blocked) == len(blocked_ids):
                blocked_passengers = sum(v.passengers for v in blocked)
            if inserted_vehicle is not None and len(blocked) == len(blocked_ids):
                # Still blocked at the end: delay so far, censored at the end.
                insertion_vehicle = inserted_vehicle + sum(final.time_s - v.depart_s for v in blocked)
                insertion_person = inserted_person + sum((final.time_s - v.depart_s) * v.passengers for v in blocked)
                due_passengers = sum(t.passengers for t in tracks) + sum(v.passengers for v in blocked)
        elif not blocked_ids:
            insertion_vehicle, insertion_person = inserted_vehicle, inserted_person
            due_passengers = sum(t.passengers for t in tracks)

        return DemandMetrics(
            planned_vehicles=planned_vehicles,
            planned_passengers=planned_passengers,
            departed_vehicles=final.departed_vehicles,
            due_vehicles=due,
            not_departed_vehicles=not_departed,
            blocked_at_end_vehicles=len(blocked_ids),
            max_blocked_vehicles=self._max_blocked,
            not_yet_due_vehicles=not_yet_due,
            insertion_delay_vehicle_s=rounded(insertion_vehicle),
            insertion_delay_person_s=rounded(insertion_person),
            mean_insertion_delay_s=rounded(None if insertion_vehicle is None else safe_div(insertion_vehicle, due)),
            blocked_vehicle_seconds=rounded(self._blocked_vehicle_s),
            mean_demand_delay_vehicle_s=rounded(
                None if insertion_vehicle is None else safe_div(insertion_vehicle + vehicle_wait, due)
            ),
            mean_demand_delay_person_s=rounded(
                None if insertion_person is None or due_passengers is None
                else safe_div(insertion_person + person_wait, due_passengers)
            ),
            blocked_at_end_passengers=blocked_passengers,
        )

    @staticmethod
    def _emergency(data: Mapping[str, Any] | None) -> EmergencyMetrics:
        records: Iterable[Mapping[str, Any]] = (data or {}).get("ambulances", [])
        records = list(records)
        if data is None:
            return EmergencyMetrics(0, 0, None, None, None, None)
        crossings = [r["cleared_s"] - r["first_seen_s"] for r in records if r.get("cleared_s") is not None]
        return EmergencyMetrics(
            ambulances_seen=len(records),
            ambulances_cleared=sum(r.get("outcome") == "cleared" for r in records),
            total_ambulance_waiting_s=data.get("total_ambulance_waiting_s") if records else None,
            max_ambulance_waiting_s=data.get("max_ambulance_waiting_s") if records else None,
            mean_ambulance_crossing_s=rounded(safe_div(sum(crossings), len(crossings))),
            total_priority_active_s=data.get("total_priority_active_s") if records else None,
        )
