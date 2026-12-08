"""Typed, validated traffic scenario parameters.

All rates, vehicle mixes and passenger counts here are *simulation
assumptions* chosen to stress different control behaviours.  They are not
calibrated against real city measurements.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field, replace
from types import MappingProxyType
from typing import Any, Mapping

from simulation.config import PassengerAssumptions


APPROACHES = ("north", "south", "east", "west")
TURNS = ("right", "straight", "left")

# Sanity limits that catch typos; they are not capacity estimates.
MAX_APPROACH_VPH = 3600.0
MAX_DENSITY = 5.0
MAX_DURATION_S = 86_400.0


class ScenarioValidationError(ValueError):
    pass


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ScenarioValidationError(message)


def _finite(value: float) -> bool:
    return isinstance(value, (int, float)) and math.isfinite(value)


@dataclass(frozen=True)
class TurnRatios:
    right: float = 0.2
    straight: float = 0.6
    left: float = 0.2

    def __post_init__(self) -> None:
        values = self.as_dict()
        _require(all(_finite(v) and v >= 0 for v in values.values()), f"turn ratios must be >= 0: {values}")
        _require(math.isclose(sum(values.values()), 1.0, abs_tol=1e-6), f"turn ratios must sum to 1: {values}")

    def as_dict(self) -> dict[str, float]:
        return {"right": self.right, "straight": self.straight, "left": self.left}


@dataclass(frozen=True)
class ApproachDemand:
    """Arrival rate and vehicle mix of one approach."""

    vehicles_per_hour: float
    bus_share: float = 0.05
    turns: TurnRatios = field(default_factory=TurnRatios)

    def __post_init__(self) -> None:
        _require(
            _finite(self.vehicles_per_hour) and 0 <= self.vehicles_per_hour <= MAX_APPROACH_VPH,
            f"vehicles_per_hour must be within [0, {MAX_APPROACH_VPH}]: {self.vehicles_per_hour}",
        )
        _require(_finite(self.bus_share) and 0 <= self.bus_share <= 1, f"bus_share must be within [0, 1]: {self.bus_share}")

    @property
    def car_share(self) -> float:
        return 1.0 - self.bus_share


@dataclass(frozen=True)
class AmbulanceEvent:
    """One ambulance entering from ``approach`` at ``time_s``."""

    approach: str
    time_s: float
    turn: str = "straight"

    def __post_init__(self) -> None:
        _require(self.approach in APPROACHES, f"unknown ambulance approach {self.approach!r}; use {APPROACHES}")
        _require(self.turn in TURNS, f"unknown ambulance turn {self.turn!r}; use {TURNS}")
        _require(_finite(self.time_s) and self.time_s >= 0, f"ambulance time must be >= 0: {self.time_s}")


@dataclass(frozen=True)
class ScenarioDefinition:
    scenario_id: str
    title: str
    description: str
    demand: Mapping[str, ApproachDemand]
    duration_s: float = 600.0
    seed: int = 42
    # Multiplies every approach's vehicles_per_hour.
    density: float = 1.0
    passengers: PassengerAssumptions = field(default_factory=PassengerAssumptions)
    ambulances: tuple[AmbulanceEvent, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "demand", MappingProxyType(dict(self.demand)))
        object.__setattr__(self, "ambulances", tuple(self.ambulances))
        _require(bool(self.scenario_id) and self.scenario_id.replace("_", "").isalnum(),
                 f"scenario_id must be alphanumeric/underscore: {self.scenario_id!r}")
        _require(set(self.demand) == set(APPROACHES),
                 f"demand must define exactly the approaches {APPROACHES}, got {sorted(self.demand)}")
        _require(_finite(self.duration_s) and 0 < self.duration_s <= MAX_DURATION_S,
                 f"duration_s must be within (0, {MAX_DURATION_S}]: {self.duration_s}")
        _require(isinstance(self.seed, int) and not isinstance(self.seed, bool) and self.seed >= 0,
                 f"seed must be a non-negative integer: {self.seed!r}")
        _require(_finite(self.density) and 0 < self.density <= MAX_DENSITY,
                 f"density must be within (0, {MAX_DENSITY}]: {self.density}")
        _require(any(d.vehicles_per_hour > 0 for d in self.demand.values()) or bool(self.ambulances),
                 "scenario has no traffic demand")
        for event in self.ambulances:
            _require(event.time_s < self.duration_s,
                     f"ambulance at {event.time_s}s is outside the {self.duration_s}s simulation")

    def with_overrides(
        self,
        *,
        duration_s: float | None = None,
        seed: int | None = None,
        density: float | None = None,
        passengers: PassengerAssumptions | None = None,
        bus_share: float | None = None,
        turns: TurnRatios | None = None,
        arrival_rates: Mapping[str, float] | None = None,
        ambulances: tuple[AmbulanceEvent, ...] | None = None,
    ) -> ScenarioDefinition:
        """Return a validated copy; ``bus_share``/``turns`` apply to every approach."""

        unknown = set(arrival_rates or {}) - set(APPROACHES)
        _require(not unknown, f"unknown approaches in arrival rates: {sorted(unknown)}")
        demand = {}
        for name, approach in self.demand.items():
            changes: dict[str, Any] = {}
            if arrival_rates and name in arrival_rates:
                changes["vehicles_per_hour"] = arrival_rates[name]
            if bus_share is not None:
                changes["bus_share"] = bus_share
            if turns is not None:
                changes["turns"] = turns
            demand[name] = replace(approach, **changes)

        updates: dict[str, Any] = {"demand": demand}
        for key, value in (("duration_s", duration_s), ("seed", seed), ("density", density),
                           ("passengers", passengers), ("ambulances", ambulances)):
            if value is not None:
                updates[key] = value
        return replace(self, **updates)

    def to_dict(self) -> dict[str, Any]:
        # asdict() cannot deep-copy the read-only demand mapping.
        return {
            "scenario_id": self.scenario_id,
            "title": self.title,
            "description": self.description,
            "demand": {name: asdict(d) for name, d in self.demand.items()},
            "duration_s": self.duration_s,
            "seed": self.seed,
            "density": self.density,
            "passengers": self.passengers.as_dict(),
            "ambulances": [asdict(event) for event in self.ambulances],
        }

    def fingerprint(self) -> str:
        """Short hash of every parameter that shapes the generated demand."""

        payload = {k: v for k, v in self.to_dict().items() if k not in {"title", "description"}}
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(canonical.encode()).hexdigest()[:12]
