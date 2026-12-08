"""Run a SUMO simulation under a traffic controller and collect metrics.

These are preliminary comparison metrics for B05; the full experiment and
metric framework is planned for B07.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field

from simulation.adapters.models import PhaseKind, SerializableMixin
from simulation.adapters.observers import HALTING_SPEED_MPS
from simulation.adapters.traci_adapter import SimulationSettings, SumoSimulation
from simulation.controllers.base import TrafficController

# Label used when SUMO's static program drives the lights (B02 behaviour).
SUMO_PROGRAM = "sumo_program"


@dataclass(frozen=True)
class RunMetrics(SerializableMixin):
    controller: str
    controller_parameters: dict
    duration_s: float
    seed: int
    steps: int
    planned_vehicles: int | None
    departed_vehicles: int
    arrived_vehicles: int
    active_vehicles: int
    # Planned vehicles still outside the network at the end of the run
    # (planned - departed), split into blocked and not-yet-due vehicles.
    not_departed_vehicles: int | None
    # Due but not inserted because the entry lane was full.
    pending_vehicles: int
    # Depart time falls inside the last, unsimulated step.
    not_yet_due_vehicles: int | None
    max_pending_vehicles: int
    total_waiting_person_seconds: float
    max_waiting_time_s: float
    max_waiting_by_approach: dict[str, float]
    mean_queue_vehicles: float
    max_queue_vehicles: int
    max_queue_length_m: float
    green_switches: int
    request_statuses: dict[str, int] = field(default_factory=dict)


def run_controlled(
    settings: SimulationSettings,
    duration_s: float,
    controller: TrafficController | None = None,
    planned_vehicles: int | None = None,
) -> RunMetrics:
    """``controller=None`` leaves SUMO's own signal program in charge."""

    if duration_s <= 0:
        raise ValueError("duration_s must be greater than zero")
    waiting_person_s = 0.0
    queue_sum = 0
    max_queue = 0
    max_queue_m = 0.0
    max_pending = 0
    max_wait_by_approach: dict[str, float] = {}
    statuses: Counter[str] = Counter()
    switches = 0

    with SumoSimulation(settings) as sim:
        snapshot = sim.start()
        if controller is not None:
            controller.reset()
            # The controller owns the lights from t=0 on, always through the
            # safety layer.
            sim.signals.take_control(snapshot.time_s)
        max_wait_by_approach = {name: 0.0 for name in snapshot.intersection.approaches}
        last_green = snapshot.intersection.signal.phase_name

        while snapshot.time_s < duration_s:
            if controller is not None:
                decision = controller.decide(snapshot.intersection, snapshot.time_s)
                if decision.phase is not None:
                    statuses[sim.request_phase(decision.phase).status.value] += 1
            previous_time = snapshot.time_s
            snapshot = sim.step()
            step_s = snapshot.time_s - previous_time

            # Same definition as the B02 runner: every vehicle below SUMO's
            # halting speed counts its passengers for the whole step.
            waiting_person_s += step_s * sum(
                v.passengers for v in snapshot.vehicles if v.speed_mps < HALTING_SPEED_MPS
            )
            intersection = snapshot.intersection
            queued = sum(a.queue_vehicles for a in intersection.approaches.values())
            queue_sum += queued
            max_queue = max(max_queue, queued)
            max_queue_m = max([max_queue_m, *(a.queue_length_m for a in intersection.approaches.values())])
            max_pending = max(max_pending, snapshot.pending_vehicles)
            for name, approach in intersection.approaches.items():
                max_wait_by_approach[name] = max(max_wait_by_approach[name], approach.max_waiting_time_s)
            signal = intersection.signal
            if signal.kind is PhaseKind.GREEN and signal.phase_name != last_green:
                switches += 1
                last_green = signal.phase_name

    not_departed = None if planned_vehicles is None else planned_vehicles - snapshot.departed_vehicles
    return RunMetrics(
        controller=controller.controller_id if controller else SUMO_PROGRAM,
        controller_parameters=controller.parameters() if controller else {},
        duration_s=float(duration_s),
        seed=settings.seed,
        steps=snapshot.step,
        planned_vehicles=planned_vehicles,
        departed_vehicles=snapshot.departed_vehicles,
        arrived_vehicles=snapshot.arrived_vehicles,
        active_vehicles=snapshot.active_vehicles,
        not_departed_vehicles=not_departed,
        pending_vehicles=snapshot.pending_vehicles,
        not_yet_due_vehicles=None if not_departed is None else not_departed - snapshot.pending_vehicles,
        max_pending_vehicles=max_pending,
        total_waiting_person_seconds=round(waiting_person_s, 3),
        max_waiting_time_s=max(max_wait_by_approach.values(), default=0.0),
        max_waiting_by_approach=max_wait_by_approach,
        mean_queue_vehicles=round(queue_sum / snapshot.step, 3) if snapshot.step else 0.0,
        max_queue_vehicles=max_queue,
        max_queue_length_m=round(max_queue_m, 2),
        green_switches=switches,
        request_statuses=dict(statuses),
    )
