"""Emergency vehicle (ambulance) priority, independent of the control algorithm.

``EmergencyPriority`` tracks every ambulance through the junction and, when
enabled, decides which green phase the signal must show for it.
``PriorityAwareController`` wraps any :class:`TrafficController` (fixed-time,
density-based, later DQN): while a priority is active the layer's phase wins,
otherwise the wrapped algorithm decides.  Every request still goes through
:class:`SafeSignalController`, so minimum green, yellow, all-red and conflict
rules are never bypassed: a red approach gets green only after the running
green has reached its minimum and the clearance intervals have elapsed.

Lifecycle of one ambulance (stages come from :class:`AmbulanceState`)::

    approaching --(distance to stop line <= detection_distance_m)--> detected
        --(selected by policy)--> priority active: its phase is requested
        every step (holds it if green; queued/redirected safely if not)
    in_junction --> exiting --(lane position >= clearance_distance_m)--> cleared
        --> priority released, normal control resumes

The priority also ends when the ambulance vanishes (arrived, removed or
teleported: "lost") or after ``max_priority_s`` ("timed_out"), so it can never
stay active forever.  A cleared, lost or timed-out ambulance never triggers
priority again.

Assumptions: ambulances are vehicles with vClass ``emergency``; their route
determines the movement (approach -> exit edge); a phase supports the
movement when every signal link of that movement is green in the phase.  In
this program all greens are permissive (lowercase ``g``), so a turning
ambulance still yields to conflicting streams as SUMO's right-of-way demands.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace
from enum import StrEnum
from typing import Any

from simulation.adapters.models import (
    AmbulanceStage,
    AmbulanceState,
    IntersectionState,
    PhaseKind,
    SerializableMixin,
)
from simulation.controllers.base import ControlContext, ControlDecision, StepContext, TrafficController

from simulation.metrics.definitions import HALTING_SPEED_MPS


class PriorityPolicy(StrEnum):
    # Closest ambulance to its stop line first; ties by vehicle id.
    NEAREST = "nearest"
    # Earliest detected first; ties by distance, then vehicle id.
    FIRST_DETECTED = "first_detected"


class PriorityStatus(StrEnum):
    NONE = "none"  # not (yet) within detection distance
    DISABLED = "disabled"  # detected, but priority is switched off
    WAITING = "waiting"  # detected, another ambulance is being served
    ACTIVE = "active"
    RELEASED = "released"  # served until it cleared or vanished
    TIMED_OUT = "timed_out"
    UNSUPPORTED = "unsupported"  # no green phase serves its movement
    MISSED = "missed"  # left the approach before it could be served


class CrossingOutcome(StrEnum):
    IN_NETWORK = "in_network"
    CLEARED = "cleared"
    LOST = "lost"


@dataclass(frozen=True)
class EmergencyPriorityConfig:
    enabled: bool = True
    # Priority is requested once the ambulance is this close to its stop line.
    detection_distance_m: float = 150.0
    # Upper bound for one ambulance's priority, from request to release.
    max_priority_s: float = 120.0
    policy: PriorityPolicy = PriorityPolicy.NEAREST
    # Crossing is complete once the ambulance front is this far along its
    # exit edge (10 m clears the 5.5 m ambulance's rear from the junction).
    clearance_distance_m: float = 10.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "policy", PriorityPolicy(self.policy))
        for name in ("detection_distance_m", "max_priority_s", "clearance_distance_m"):
            value = getattr(self, name)
            if not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite, non-negative number: {value}")
        if self.detection_distance_m == 0 or self.max_priority_s == 0:
            raise ValueError("detection_distance_m and max_priority_s must be > 0")


@dataclass
class AmbulanceRecord(SerializableMixin):
    vehicle_id: str
    first_seen_s: float
    approach: str | None = None
    exit_approach: str | None = None
    target_phase: str | None = None
    protected_movement: bool | None = None
    detected_s: float | None = None
    priority_requested_s: float | None = None
    # First time a phase serving its movement was green while it approached
    # (recorded with and without priority, for comparison).
    green_at_s: float | None = None
    entered_junction_s: float | None = None
    cleared_s: float | None = None
    priority_released_s: float | None = None
    priority_active_s: float = 0.0
    total_waiting_s: float = 0.0
    status: PriorityStatus = PriorityStatus.NONE
    outcome: CrossingOutcome = CrossingOutcome.IN_NETWORK
    last_seen_s: float = field(default=0.0, repr=False)

    @property
    def finished(self) -> bool:
        return self.outcome is not CrossingOutcome.IN_NETWORK


@dataclass(frozen=True)
class EmergencyDecision(SerializableMixin):
    phase: str | None
    vehicle_id: str | None
    reason: str

    @property
    def active(self) -> bool:
        return self.phase is not None


class EmergencyPriority:
    """Ambulance tracking and priority decisions; no TraCI access."""

    def __init__(self, config: EmergencyPriorityConfig | None = None) -> None:
        self.config = config or EmergencyPriorityConfig()
        self.context: ControlContext | None = None
        self.reset()

    def reset(self) -> None:
        self.records: dict[str, AmbulanceRecord] = {}
        self._active: str | None = None
        self._last_time: float | None = None
        self._distances: dict[str, float] = {}

    def attach(self, context: ControlContext) -> None:
        self.context = context

    @property
    def active_vehicle(self) -> str | None:
        return self._active

    # -- main entry point ---------------------------------------------------

    def update(self, observation: IntersectionState, now: float) -> EmergencyDecision:
        if self.context is None:
            raise RuntimeError("EmergencyPriority.attach() must be called before update()")
        dt = 0.0 if self._last_time is None else now - self._last_time
        self._last_time = now

        self._distances = {
            a.vehicle_id: a.distance_to_stop_line_m
            for a in observation.ambulances
            if a.distance_to_stop_line_m is not None
        }
        seen: set[str] = set()
        for ambulance in observation.ambulances:
            record = self.records.get(ambulance.vehicle_id)
            if record is None:
                record = self.records[ambulance.vehicle_id] = AmbulanceRecord(ambulance.vehicle_id, first_seen_s=now)
            elif record.finished:
                continue
            else:
                if ambulance.speed_mps < HALTING_SPEED_MPS:
                    record.total_waiting_s += dt
            record.last_seen_s = now
            seen.add(ambulance.vehicle_id)
            self._track(record, ambulance, observation, now)

        for record in self.records.values():
            if not record.finished and record.vehicle_id not in seen:
                # Arrived, removed or teleported out of the network.
                passed = record.entered_junction_s is not None
                self._finish(record, CrossingOutcome.CLEARED if passed else CrossingOutcome.LOST, now)

        return self._decide(now)

    def metrics(self) -> dict[str, Any]:
        records = sorted(self.records.values(), key=lambda r: (r.first_seen_s, r.vehicle_id))
        waits = [r.total_waiting_s for r in records]
        return {
            "config": {**asdict(self.config), "policy": self.config.policy.value},
            "ambulances_seen": len(records),
            "ambulances_cleared": sum(r.outcome is CrossingOutcome.CLEARED for r in records),
            "total_ambulance_waiting_s": round(sum(waits), 3),
            "max_ambulance_waiting_s": round(max(waits, default=0.0), 3),
            "total_priority_active_s": round(sum(r.priority_active_s for r in records), 3),
            "ambulances": [
                {k: v for k, v in r.to_dict().items() if k != "last_seen_s"} for r in records
            ],
        }

    # -- tracking -------------------------------------------------------------

    def _track(self, record: AmbulanceRecord, ambulance: AmbulanceState, observation: IntersectionState, now: float) -> None:
        record.exit_approach = ambulance.exit_approach or record.exit_approach
        stage = ambulance.stage

        if stage is AmbulanceStage.APPROACHING:
            record.approach = ambulance.approach
            distance = ambulance.distance_to_stop_line_m
            if record.detected_s is None and distance is not None and distance <= self.config.detection_distance_m:
                record.detected_s = now
                self._choose_phase(record, ambulance)
        elif stage is AmbulanceStage.IN_JUNCTION:
            if record.entered_junction_s is None:
                record.entered_junction_s = now
        elif stage is AmbulanceStage.EXITING:
            if record.entered_junction_s is None:
                # Crossed the internal lanes within a single step.
                record.entered_junction_s = now
            if ambulance.lane_position_m >= self.config.clearance_distance_m:
                self._finish(record, CrossingOutcome.CLEARED, now)
                return

        if (
            record.green_at_s is None
            and record.target_phase is not None
            and stage in (AmbulanceStage.APPROACHING, AmbulanceStage.IN_JUNCTION)
            and self._phase_is_green(observation, record.target_phase)
        ):
            record.green_at_s = now
        if record.status is PriorityStatus.WAITING and stage is not AmbulanceStage.APPROACHING:
            record.status = PriorityStatus.MISSED

    def _choose_phase(self, record: AmbulanceRecord, ambulance: AmbulanceState) -> None:
        assert self.context is not None
        layout = self.context.layout
        to_edge = None
        if record.exit_approach is not None:
            to_edge = layout.exits[record.exit_approach][0]
        candidates = self.context.serving_phases(ambulance.road_id, to_edge)
        if not candidates:
            record.status = PriorityStatus.UNSUPPORTED
            return
        # Prefer a protected green; otherwise the first serving phase in
        # program order (deterministic).
        phase, protected = max(candidates, key=lambda item: (item[1], -item[0].index))
        record.target_phase = phase.name
        record.protected_movement = protected
        record.status = PriorityStatus.WAITING if self.config.enabled else PriorityStatus.DISABLED

    def _finish(self, record: AmbulanceRecord, outcome: CrossingOutcome, now: float) -> None:
        record.outcome = outcome
        if outcome is CrossingOutcome.CLEARED:
            record.cleared_s = now
        if self._active == record.vehicle_id:
            self._release(record, PriorityStatus.RELEASED, now)
        elif record.status is PriorityStatus.WAITING:
            record.status = PriorityStatus.MISSED

    def _release(self, record: AmbulanceRecord, status: PriorityStatus, now: float) -> None:
        record.status = status
        record.priority_released_s = now
        requested = now if record.priority_requested_s is None else record.priority_requested_s
        record.priority_active_s = round(now - requested, 3)
        self._active = None

    # -- decisions ------------------------------------------------------------

    def _decide(self, now: float) -> EmergencyDecision:
        if not self.config.enabled:
            return EmergencyDecision(None, None, "priority disabled")

        if self._active is not None:
            record = self.records[self._active]
            assert record.priority_requested_s is not None
            if now - record.priority_requested_s >= self.config.max_priority_s:
                self._release(record, PriorityStatus.TIMED_OUT, now)

        if self._active is None:
            waiting = [r for r in self.records.values() if r.status is PriorityStatus.WAITING]
            if not waiting:
                return EmergencyDecision(None, None, "no ambulance needs priority")
            record = min(waiting, key=self._policy_key)
            record.status = PriorityStatus.ACTIVE
            record.priority_requested_s = now
            self._active = record.vehicle_id

        record = self.records[self._active]
        return EmergencyDecision(record.target_phase, record.vehicle_id, f"priority for {record.vehicle_id}")

    def _policy_key(self, record: AmbulanceRecord) -> tuple:
        # Distance is only known for ambulances still on an approach; the
        # waiting list holds only those.
        distance = self._distances.get(record.vehicle_id, math.inf)
        if self.config.policy is PriorityPolicy.FIRST_DETECTED:
            return (record.detected_s, distance, record.vehicle_id)
        return (distance, record.vehicle_id)

    @staticmethod
    def _phase_is_green(observation: IntersectionState, phase: str) -> bool:
        signal = observation.signal
        return signal.kind is PhaseKind.GREEN and signal.phase_name == phase


class PriorityAwareController(TrafficController):
    """Runs ``base`` normally and lets ``priority`` override it when active."""

    def __init__(self, base: TrafficController, priority: EmergencyPriority) -> None:
        super().__init__(base.phase_groups)
        self.base = base
        self.priority = priority
        self.controller_id = base.controller_id  # type: ignore[misc]
        self.last_decision: EmergencyDecision | None = None

    def reset(self) -> None:
        self.base.reset()
        self.priority.reset()

    def attach(self, context: ControlContext) -> None:
        self.base.attach(context)
        self.priority.attach(context)

    def observe(self, observation: IntersectionState, now: float) -> None:
        self.base.observe(observation, now)

    def on_step(self, context: StepContext) -> None:
        self.base.on_step(replace(context, priority_vehicle=self.priority.active_vehicle))

    def decide(self, observation: IntersectionState, now: float) -> ControlDecision:
        emergency = self.last_decision = self.priority.update(observation, now)
        if emergency.active:
            # The base algorithm keeps its timers current but does not decide.
            self.base.observe(observation, now)
            # Requested every step: holds the phase if green (and clears any
            # queued switch away from it), otherwise switches safely.
            return ControlDecision(emergency.phase, f"emergency: {emergency.reason}")
        return self.base.decide(observation, now)

    def parameters(self) -> dict[str, Any]:
        config = self.priority.config
        return {**self.base.parameters(), "ambulance_priority": {**asdict(config), "policy": config.policy.value}}
