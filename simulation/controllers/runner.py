"""Run a SUMO simulation under a traffic controller and collect metrics.

All metric values come from :class:`simulation.metrics.MetricsCollector`;
``RunMetrics`` keeps the B05/B06 field names on top of that report.
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Sequence

from simulation.adapters.models import PhaseKind, SerializableMixin
from simulation.adapters.traci_adapter import SimulationSettings, SumoSimulation
from simulation.controllers.base import ControlContext, StepContext, TrafficController
from simulation.controllers.emergency import EmergencyPriority, EmergencyPriorityConfig, PriorityAwareController
from simulation.metrics.collector import MetricsCollector, MetricsConfig, PlannedVehicle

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
    # Waiting of everyone except emergency vehicles, to show how ambulance
    # priority affects other traffic.
    non_emergency_waiting_person_seconds: float = 0.0
    non_emergency_waiting_vehicle_seconds: float = 0.0
    ambulance_priority: bool = False
    # Ambulance tracking (always recorded, also with priority off).
    emergency: dict | None = None
    # Full B07 metric report (MetricsReport.to_dict()); the fields above are
    # derived from it and kept for backward compatibility.
    report: dict | None = None


def run_controlled(
    settings: SimulationSettings,
    duration_s: float,
    controller: TrafficController | None = None,
    planned_vehicles: int | None = None,
    emergency: EmergencyPriorityConfig | None = None,
    planned: Sequence[PlannedVehicle] | None = None,
    metrics_config: MetricsConfig | None = None,
) -> RunMetrics:
    """``controller=None`` leaves SUMO's own signal program in charge.

    ``emergency`` enables the ambulance priority layer on top of
    ``controller``; without it ambulances are still tracked for metrics.
    ``planned`` (the generated demand) enables the insertion and demand-based
    delay metrics.  Every metric comes from :class:`MetricsCollector`.
    """

    if duration_s <= 0:
        raise ValueError("duration_s must be greater than zero")
    priority_on = emergency is not None and emergency.enabled
    if priority_on and controller is None:
        raise ValueError("ambulance priority needs a controller")
    tracker = EmergencyPriority(emergency or EmergencyPriorityConfig(enabled=False))
    if controller is not None:
        controller = PriorityAwareController(controller, tracker)
    if planned is not None:
        planned_vehicles = len(planned)

    statuses: Counter[str] = Counter()
    switches = 0
    started = time.perf_counter()

    with SumoSimulation(settings) as sim:
        snapshot = sim.start()
        collector = MetricsCollector(
            tuple(snapshot.intersection.approaches), metrics_config or MetricsConfig(), planned
        )
        collector.observe(snapshot, 0.0)
        context = ControlContext.from_signals(sim.signals, settings.layout)
        tracker.attach(context)
        if controller is not None:
            controller.reset()
            controller.attach(context)
            # The controller owns the lights from t=0 on, always through the
            # safety layer.
            sim.signals.take_control(snapshot.time_s)
        last_green = snapshot.intersection.signal.phase_name

        while snapshot.time_s < duration_s:
            if controller is not None:
                controller.on_step(StepContext(snapshot, collector, sim.signals.timings))
                decision = controller.decide(snapshot.intersection, snapshot.time_s)
                if decision.phase is not None:
                    statuses[sim.request_phase(decision.phase).status.value] += 1
            else:
                tracker.update(snapshot.intersection, snapshot.time_s)
            previous_time = snapshot.time_s
            snapshot = sim.step()
            collector.observe(snapshot, snapshot.time_s - previous_time)
            signal = snapshot.intersection.signal
            if signal.kind is PhaseKind.GREEN and signal.phase_name != last_green:
                switches += 1
                last_green = signal.phase_name

    emergency_data = tracker.metrics()
    report = collector.report(snapshot, emergency_data, time.perf_counter() - started)
    demand, waiting, queue = report.demand, report.waiting, report.queue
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
        pending_vehicles=demand.blocked_at_end_vehicles,
        not_yet_due_vehicles=None if not_departed is None else not_departed - demand.blocked_at_end_vehicles,
        max_pending_vehicles=demand.max_blocked_vehicles,
        total_waiting_person_seconds=waiting.total_person_waiting_s,
        max_waiting_time_s=waiting.max_consecutive_waiting_s or 0.0,
        max_waiting_by_approach={
            name: a.max_consecutive_waiting_s for name, a in report.approaches.items() if name != "unknown"
        },
        mean_queue_vehicles=queue.mean_queue_vehicles or 0.0,
        max_queue_vehicles=queue.max_queue_vehicles,
        max_queue_length_m=queue.max_queue_length_m,
        green_switches=switches,
        request_statuses=dict(statuses),
        non_emergency_waiting_person_seconds=waiting.non_emergency_person_waiting_s,
        non_emergency_waiting_vehicle_seconds=waiting.non_emergency_vehicle_waiting_s,
        ambulance_priority=priority_on,
        emergency=emergency_data,
        report=report.to_dict(),
    )
