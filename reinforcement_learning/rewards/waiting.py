"""Decision-interval rewards in vehicle-seconds and person-seconds."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from numbers import Real

from simulation.adapters.models import SerializableMixin
from simulation.environment import RewardSignals


def _nonnegative(name: str, value: Real) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or value < 0:
        raise ValueError(f"{name} must be finite and non-negative; got {value!r}")
    return float(value)


def _positive(name: str, value: Real) -> float:
    result = _nonnegative(name, value)
    if result == 0:
        raise ValueError(f"{name} must be > 0")
    return result


@dataclass(frozen=True)
class RewardBreakdown(SerializableMixin):
    cost_unit: str
    network_waiting_cost: float
    blocked_waiting_cost: float
    fairness_excess_s2: float
    fairness_penalty: float
    raw_cost: float
    scale: float
    reward: float
    vehicle_regularization: float = 0.0


def _normalize(
    unit: str, waiting: float, blocked: float, excess: float, fairness_penalty: float, scale: float,
    vehicle_regularization: float = 0.0,
) -> RewardBreakdown:
    cost = waiting + blocked + fairness_penalty + vehicle_regularization
    reward = -cost / scale
    if not isfinite(reward):
        raise ValueError("normalized waiting reward must be finite")
    return RewardBreakdown(unit, waiting, blocked, excess, fairness_penalty, cost, scale, reward, vehicle_regularization)


@dataclass(frozen=True)
class StandardReward:
    scale: float = 100.0
    observation_profile: str = "standard_v1"

    def __post_init__(self) -> None:
        _positive("scale", self.scale)

    def __call__(self, signals: RewardSignals) -> RewardBreakdown:
        waiting = _nonnegative("vehicle_waiting_delta_s", signals.vehicle_waiting_delta_s)
        blocked = _nonnegative("blocked_vehicle_seconds_delta", signals.blocked_vehicle_seconds_delta)
        return _normalize("vehicle_s", waiting, blocked, 0.0, 0.0, self.scale)


@dataclass(frozen=True)
class HumanCentricReward:
    scale: float = 500.0
    fairness_weight: float = 1.0  # persons / vehicle
    observation_profile: str = "human_centric_v1"
    vehicle_weight: float = 0.0  # persons / vehicle

    def __post_init__(self) -> None:
        _positive("scale", self.scale)
        _nonnegative("fairness_weight", self.fairness_weight)
        _nonnegative("vehicle_weight", self.vehicle_weight)

    def __call__(self, signals: RewardSignals) -> RewardBreakdown:
        waiting = _nonnegative("person_waiting_delta_s", signals.person_waiting_delta_s)
        blocked = signals.blocked_person_seconds_delta
        if blocked is None:
            if _nonnegative("blocked_vehicle_seconds_delta", signals.blocked_vehicle_seconds_delta) > 0:
                raise ValueError("blocked passenger waiting is unknown; provide planned passenger demand")
            blocked = 0.0
        blocked = _nonnegative("blocked_person_seconds_delta", blocked)
        excess = _nonnegative("excess_waiting_integral_delta_s2", signals.excess_waiting_integral_delta_s2)
        threshold = _positive("waiting_threshold_s", signals.waiting_threshold_s)
        penalty = self.fairness_weight * (excess / threshold) if self.fairness_weight else 0.0
        vehicle_cost = 0.0
        if self.vehicle_weight:
            vehicle_cost = self.vehicle_weight * (
                _nonnegative("vehicle_waiting_delta_s", signals.vehicle_waiting_delta_s)
                + _nonnegative("blocked_vehicle_seconds_delta", signals.blocked_vehicle_seconds_delta)
            )
        return _normalize("person_s", waiting, blocked, excess, penalty, self.scale, vehicle_cost)
