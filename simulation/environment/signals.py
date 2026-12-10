"""Per-decision-interval quantities for reward functions written elsewhere.

TrafficMind does not define a reward: these are the raw ingredients, taken
from the B07 :class:`MetricsCollector` so they use exactly the formulas of
docs/metrics.md.  ``*_delta`` fields are changes over the last decision
interval (value at the end minus value at the start).
"""

from __future__ import annotations

from dataclasses import dataclass

from simulation.adapters.models import SerializableMixin, SimulationSnapshot
from simulation.metrics.collector import RunningTotals
from simulation.metrics.definitions import DEFAULT_WAITING_THRESHOLD_S


@dataclass(frozen=True)
class RewardSignals(SerializableMixin):
    interval_s: float
    # Accumulated waiting added during the interval (vehicle·s, person·s).
    vehicle_waiting_delta_s: float
    person_waiting_delta_s: float
    # Queues at the end of the interval.
    queue_vehicles_total: int
    queue_vehicles_by_approach: dict[str, int]
    queue_length_m_by_approach: dict[str, float]
    # Junction crossings and route completions during the interval.
    crossed_vehicles_delta: int
    crossed_passengers_delta: int
    completed_vehicles_delta: int
    completed_passengers_delta: int
    # Largest accumulated waiting of a vehicle still in the network / overall.
    max_active_vehicle_waiting_s: float | None
    max_vehicle_waiting_s: float | None
    # Insertion delay: vehicles (and their passengers, if the planned demand
    # is known) waiting outside the network, and SUMO depart delays of
    # vehicles inserted during the interval.
    blocked_vehicles_now: int
    blocked_vehicle_seconds_delta: float
    blocked_person_seconds_delta: float | None
    inserted_depart_delay_delta_s: float
    # Signal behaviour during the interval.
    green_switches: int
    phase_changed: bool
    # Ambulance priority.
    emergency_priority_active: bool
    emergency_vehicle: str | None
    emergency_override: bool
    # Integral of excess accumulated waiting while stopped (vehicle·s²).
    excess_waiting_integral_delta_s2: float = 0.0
    waiting_threshold_s: float = DEFAULT_WAITING_THRESHOLD_S


def reward_signals(
    before: RunningTotals,
    after: RunningTotals,
    crossed_before: tuple[int, int],
    snapshot: SimulationSnapshot,
    *,
    green_switches: int,
    emergency_vehicle: str | None,
    emergency_override: bool,
    waiting_threshold_s: float = DEFAULT_WAITING_THRESHOLD_S,
) -> RewardSignals:
    approaches = snapshot.intersection.approaches
    throughput = snapshot.intersection.throughput
    blocked_person = (
        None if after.blocked_person_seconds is None or before.blocked_person_seconds is None
        else round(after.blocked_person_seconds - before.blocked_person_seconds, 6)
    )
    return RewardSignals(
        interval_s=round(after.simulated_s - before.simulated_s, 6),
        vehicle_waiting_delta_s=round(after.vehicle_waiting_s - before.vehicle_waiting_s, 6),
        person_waiting_delta_s=round(after.person_waiting_s - before.person_waiting_s, 6),
        queue_vehicles_total=sum(a.queue_vehicles for a in approaches.values()),
        queue_vehicles_by_approach={n: a.queue_vehicles for n, a in approaches.items()},
        queue_length_m_by_approach={n: a.queue_length_m for n, a in approaches.items()},
        crossed_vehicles_delta=throughput.vehicles_total - crossed_before[0],
        crossed_passengers_delta=throughput.passengers_total - crossed_before[1],
        completed_vehicles_delta=after.completed_vehicles - before.completed_vehicles,
        completed_passengers_delta=after.completed_passengers - before.completed_passengers,
        max_active_vehicle_waiting_s=after.max_active_vehicle_waiting_s,
        max_vehicle_waiting_s=after.max_vehicle_waiting_s,
        blocked_vehicles_now=len(snapshot.pending_vehicle_ids),
        blocked_vehicle_seconds_delta=round(after.blocked_vehicle_seconds - before.blocked_vehicle_seconds, 6),
        blocked_person_seconds_delta=blocked_person,
        inserted_depart_delay_delta_s=round(after.inserted_depart_delay_s - before.inserted_depart_delay_s, 6),
        green_switches=green_switches,
        phase_changed=green_switches > 0,
        emergency_priority_active=emergency_vehicle is not None,
        emergency_vehicle=emergency_vehicle,
        emergency_override=emergency_override,
        excess_waiting_integral_delta_s2=round(
            after.excess_waiting_integral_s2 - before.excess_waiting_integral_s2, 6
        ),
        waiting_threshold_s=waiting_threshold_s,
    )
