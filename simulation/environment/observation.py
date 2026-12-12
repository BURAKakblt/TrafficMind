"""Versioned, fixed-order observation schemas for learned signal controllers.

Two profiles share one common base:

* ``standard_v1`` (Standard DQN): the 36 base features only; vehicle-centric,
  no passenger counts and no person-weighted values.
* ``human_centric_v1`` (Human-Centric DQN): the same 36 base features at the
  same indices, followed by 8 person features (passengers and person-weighted
  waiting per approach): 44 features.

Every feature is a float (store as float32).  ``values`` holds raw values in
the listed unit; ``normalized`` holds ``clip(value / scale, 0, 1)`` with the
fixed scales below.  Scales are part of the schema: changing one (or the
order) requires a new profile version, and models record ``schema_id`` so a
mismatch is detected at load time.

Missing values: approach features are 0 when an approach is empty; ambulance
distance is 0 with ``ambulance.distance_missing = 1`` when no ambulance is on
an approach.  No NaN is ever produced.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any

from simulation.adapters.models import PhaseKind, SerializableMixin
from simulation.controllers.base import StepContext

APPROACHES = ("north", "south", "east", "west")
PHASE_GROUPS = (("north_south", "north-south-green"), ("east_west", "east-west-green"))


@dataclass(frozen=True)
class FeatureSpec:
    name: str
    unit: str
    scale: float
    description: str


def _per_approach(feature: str, unit: str, scale: float, description: str) -> list[FeatureSpec]:
    return [FeatureSpec(f"{a}.{feature}", unit, scale, f"{description} ({a} approach)") for a in APPROACHES]


BASE_FEATURES: tuple[FeatureSpec, ...] = (
    *_per_approach("vehicle_count", "vehicles", 60.0, "vehicles on the incoming edge"),
    *_per_approach("queue_vehicles", "vehicles", 60.0, "halting vehicles (< 0.1 m/s) on the incoming edge"),
    *_per_approach("queue_length_m", "m", 150.0, "stop line to the rear of the last halting vehicle"),
    *_per_approach("vehicle_waiting_s", "vehicle·s", 3000.0,
                   "sum of accumulated waiting of the vehicles currently on the approach"),
    *_per_approach("max_vehicle_waiting_s", "s", 300.0, "largest accumulated waiting on the approach"),
    *(FeatureSpec(f"signal.group_{g}", "flag", 1.0, f"green group {p} is shown or being cleared")
      for g, p in PHASE_GROUPS),
    FeatureSpec("signal.kind_green", "flag", 1.0, "signal shows a settled green"),
    FeatureSpec("signal.kind_yellow", "flag", 1.0, "signal shows the yellow clearance"),
    FeatureSpec("signal.kind_all_red", "flag", 1.0, "signal shows the all-red clearance"),
    FeatureSpec("signal.stage_elapsed_s", "s", 120.0, "time in the current green/yellow/all-red stage"),
    FeatureSpec("signal.min_green_reached", "flag", 1.0, "green and minimum green elapsed: a switch can start now"),
    FeatureSpec("signal.switch_pending", "flag", 1.0, "a switch is queued or a transition is running"),
    FeatureSpec("ambulance.present", "flag", 1.0, "an ambulance is anywhere in the network"),
    *(FeatureSpec(f"ambulance.approach_{a}", "flag", 1.0, f"nearest approaching ambulance comes from {a}")
      for a in APPROACHES),
    FeatureSpec("ambulance.distance_to_stop_line_m", "m", 150.0, "nearest approaching ambulance; 0 if missing"),
    FeatureSpec("ambulance.distance_missing", "flag", 1.0, "no ambulance on an approach"),
    FeatureSpec("ambulance.priority_active", "flag", 1.0, "ambulance priority currently controls the signal"),
)

HUMAN_FEATURES: tuple[FeatureSpec, ...] = (
    *_per_approach("passenger_count", "persons", 600.0, "passengers of the vehicles on the incoming edge"),
    *_per_approach("person_waiting_s", "person·s", 30000.0,
                   "passenger-weighted accumulated waiting of the vehicles on the approach"),
)


@dataclass(frozen=True)
class ObservationSchema:
    profile: str
    version: int
    features: tuple[FeatureSpec, ...]

    @property
    def size(self) -> int:
        return len(self.features)

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(f.name for f in self.features)

    @property
    def schema_id(self) -> str:
        """Profile plus a hash of names, units and scales; stored with models."""

        digest = hashlib.sha256(
            "|".join(f"{f.name}:{f.unit}:{f.scale:g}" for f in self.features).encode()
        ).hexdigest()[:12]
        return f"{self.profile}:{digest}"

    def describe(self) -> list[dict[str, Any]]:
        return [{"index": i, "name": f.name, "unit": f.unit, "scale": f.scale, "description": f.description}
                for i, f in enumerate(self.features)]


STANDARD_V1 = ObservationSchema("standard_v1", 1, BASE_FEATURES)
HUMAN_CENTRIC_V1 = ObservationSchema("human_centric_v1", 1, BASE_FEATURES + HUMAN_FEATURES)
NETWORK_FEATURES = (
    *(FeatureSpec(f"signal.target_{group}", "flag", 1.0, "queued or clearance target green group")
      for group, _ in PHASE_GROUPS),
    FeatureSpec("network.pending_vehicles", "vehicles", 100.0, "currently blocked from entering the network"),
)
BASE_V2 = tuple(
    FeatureSpec(f.name, f.unit, 6000.0, f.description) if f.name.endswith(".vehicle_waiting_s") else f
    for f in BASE_FEATURES
)
STANDARD_V2 = ObservationSchema("standard_v2", 2, BASE_V2 + NETWORK_FEATURES)
HUMAN_CENTRIC_V2 = ObservationSchema("human_centric_v2", 2, BASE_V2 + NETWORK_FEATURES + HUMAN_FEATURES)
TRAFFICMIND_V3 = ObservationSchema(
    "trafficmind_v3", 3, HUMAN_CENTRIC_V2.features + tuple(
        FeatureSpec(f"group.{group}.{name}", unit, scale, description)
        for group, _ in PHASE_GROUPS
        for name, unit, scale, description in (
            ("queue_share", "ratio", 1, "share of the two groups' stopped vehicles"),
            ("person_share", "ratio", 1, "share of the two groups' approaching passengers"),
            ("over60_share", "ratio", 1, "fraction of stopped vehicles with over 60 s cumulative waiting"),
            ("p95_wait", "s", 300, "stopped vehicles' p95 cumulative waiting"),
            ("ready", "veh", 40, "approaching vehicles at or beyond 70 m along the entry lane"),
        )
    ),
)
PROFILES = {schema.profile: schema for schema in
            (STANDARD_V1, HUMAN_CENTRIC_V1, STANDARD_V2, HUMAN_CENTRIC_V2, TRAFFICMIND_V3)}


def get_schema(profile: str) -> ObservationSchema:
    try:
        return PROFILES[profile]
    except KeyError:
        raise ValueError(f"unknown observation profile {profile!r}; available: {sorted(PROFILES)}") from None


@dataclass(frozen=True)
class Observation(SerializableMixin):
    profile: str
    schema_id: str
    time_s: float
    values: tuple[float, ...]
    normalized: tuple[float, ...]

    def as_dict(self, schema: ObservationSchema) -> dict[str, float]:
        return dict(zip(schema.names, self.values))


def build_observation(schema: ObservationSchema, context: StepContext) -> Observation:
    snapshot, collector = context.snapshot, context.collector
    intersection = snapshot.intersection
    raw: dict[str, float] = {}

    by_approach: dict[str, list] = {a: [] for a in APPROACHES}
    for vehicle in snapshot.vehicles:
        if vehicle.approach in by_approach:
            by_approach[vehicle.approach].append(vehicle)
    for a in APPROACHES:
        state = intersection.approaches.get(a)
        vehicles = by_approach[a]
        waits = [collector.waiting_of(v.vehicle_id) for v in vehicles]
        raw[f"{a}.vehicle_count"] = len(vehicles)
        raw[f"{a}.queue_vehicles"] = state.queue_vehicles if state else 0
        raw[f"{a}.queue_length_m"] = state.queue_length_m if state else 0.0
        raw[f"{a}.vehicle_waiting_s"] = sum(waits)
        raw[f"{a}.max_vehicle_waiting_s"] = max(waits, default=0.0)
        raw[f"{a}.passenger_count"] = sum(v.passengers for v in vehicles)
        raw[f"{a}.person_waiting_s"] = sum(w * v.passengers for w, v in zip(waits, vehicles))

    signal = intersection.signal
    group_phase = signal.phase_name.split(":")[0]
    for group, phase in PHASE_GROUPS:
        raw[f"signal.group_{group}"] = float(group_phase == phase)
    raw["signal.kind_green"] = float(signal.kind is PhaseKind.GREEN)
    raw["signal.kind_yellow"] = float(signal.kind is PhaseKind.YELLOW)
    raw["signal.kind_all_red"] = float(signal.kind is PhaseKind.ALL_RED)
    raw["signal.stage_elapsed_s"] = signal.elapsed_s
    raw["signal.min_green_reached"] = float(
        signal.kind is PhaseKind.GREEN and signal.elapsed_s >= context.timings.min_green_s
    )
    raw["signal.switch_pending"] = float(
        signal.pending_phase_index is not None or signal.target_phase_index is not None
    )
    if schema.version >= 2:
        target_index = signal.target_phase_index if signal.target_phase_index is not None else signal.pending_phase_index
        for group, phase in PHASE_GROUPS:
            same_group = phase == group_phase
            raw[f"signal.target_{group}"] = float(
                target_index is not None and same_group == (target_index == signal.phase_index)
            )
        raw["network.pending_vehicles"] = float(len(snapshot.pending_vehicle_ids))

    if schema.profile == TRAFFICMIND_V3.profile:
        from simulation.controllers.base import DEFAULT_PHASE_GROUPS
        from simulation.controllers.research_v2 import queue_risks

        risks = queue_risks(context, DEFAULT_PHASE_GROUPS)
        stopped = max(1, sum(r.stopped for r in risks))
        people = max(1, sum(r.people for r in risks))
        for (group, _), risk in zip(PHASE_GROUPS, risks):
            raw.update({
                f"group.{group}.queue_share": risk.stopped / stopped,
                f"group.{group}.person_share": risk.people / people,
                f"group.{group}.over60_share": risk.over60 / max(1, risk.stopped),
                f"group.{group}.p95_wait": risk.p95_wait,
                f"group.{group}.ready": risk.ready,
            })

    approaching = sorted(
        (amb for amb in intersection.ambulances if amb.approach is not None and amb.distance_to_stop_line_m is not None),
        key=lambda amb: (amb.distance_to_stop_line_m, amb.vehicle_id),
    )
    nearest = approaching[0] if approaching else None
    raw["ambulance.present"] = float(intersection.ambulance_present)
    for a in APPROACHES:
        raw[f"ambulance.approach_{a}"] = float(nearest is not None and nearest.approach == a)
    raw["ambulance.distance_to_stop_line_m"] = nearest.distance_to_stop_line_m if nearest else 0.0
    raw["ambulance.distance_missing"] = float(nearest is None)
    raw["ambulance.priority_active"] = float(context.priority_vehicle is not None)

    values = tuple(float(raw[f.name]) for f in schema.features)
    normalized = tuple(min(max(v / f.scale, 0.0), 1.0) for v, f in zip(values, schema.features))
    return Observation(schema.profile, schema.schema_id, snapshot.time_s, values, normalized)
