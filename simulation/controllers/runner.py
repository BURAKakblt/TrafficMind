"""Run a SUMO simulation under a traffic controller and collect metrics.

:class:`ControlledSession` is the step-by-step control loop (also used by the
B09 backend); :func:`run_controlled` runs it to the end.

All metric values come from :class:`simulation.metrics.MetricsCollector`;
``RunMetrics`` keeps the B05/B06 field names on top of that report.
"""

from __future__ import annotations

import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Sequence

from simulation.adapters.models import PhaseKind, SerializableMixin, SimulationSnapshot
from simulation.adapters.traci_adapter import SimulationSettings, SumoSimulation
from simulation.controllers.base import ControlContext, FairnessIntervention, StepContext, TrafficController
from simulation.controllers.emergency import EmergencyPriority, EmergencyPriorityConfig, PriorityAwareController
from simulation.controllers.learned import LearnedPolicyController
from simulation.controllers.research_v2 import AdaptiveV2
from simulation.environment.actions import ActionSpace
from simulation.metrics.collector import MetricsCollector, MetricsConfig, MetricsReport, PlannedVehicle

# Label used when SUMO's static program drives the lights (B02 behaviour).
SUMO_PROGRAM = "sumo_program"


@dataclass(frozen=True)
class PolicyDecisionEvent(SerializableMixin):
    time_s: float
    controller_id: str
    model_version: str | None
    proposed_action: int | None
    applied_action: int | None
    current_phase: str
    requested_phase: str | None
    request_status: str | None
    fairness_intervention: FairnessIntervention | None
    ambulance_priority: bool
    reason: str
    adaptive: dict | None = None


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
    fairness_interventions: list[dict] = field(default_factory=list)


class ControlledSession:
    """Step-by-step control loop shared by :func:`run_controlled` and the backend.

    ``controller=None`` leaves SUMO's own signal program in charge.
    ``emergency`` enables the ambulance priority layer on top of
    ``controller``; without it ambulances are still tracked for metrics.
    Call :meth:`start` once, then :meth:`step` until done, and :meth:`close`
    (or use it as a context manager).
    """

    def __init__(
        self,
        settings: SimulationSettings,
        controller: TrafficController | None = None,
        emergency: EmergencyPriorityConfig | None = None,
        planned: Sequence[PlannedVehicle] | None = None,
        metrics_config: MetricsConfig | None = None,
    ) -> None:
        self.priority_on = emergency is not None and emergency.enabled
        if self.priority_on and controller is None:
            raise ValueError("ambulance priority needs a controller")
        self.settings = settings
        self.tracker = EmergencyPriority(emergency or EmergencyPriorityConfig(enabled=False))
        self.controller = PriorityAwareController(controller, self.tracker) if controller is not None else None
        self.planned = planned
        self.metrics_config = metrics_config or MetricsConfig()
        self.statuses: Counter[str] = Counter()
        self.switches = 0
        self.fairness_interventions: list[FairnessIntervention] = []
        self.last_policy_decision: PolicyDecisionEvent | None = None
        self.sim: SumoSimulation | None = None
        self.snapshot: SimulationSnapshot | None = None
        self.collector: MetricsCollector | None = None
        self._last_green: str | None = None
        self._started = 0.0

    @property
    def priority_vehicle(self) -> str | None:
        return self.tracker.active_vehicle

    def start(self) -> SimulationSnapshot:
        if self.sim is not None:
            raise RuntimeError("session already started")
        self.fairness_interventions.clear()
        self.last_policy_decision = None
        self._started = time.perf_counter()
        self.sim = SumoSimulation(self.settings)
        try:
            snapshot = self.sim.start()
            self.collector = MetricsCollector(
                tuple(snapshot.intersection.approaches), self.metrics_config, self.planned
            )
            self.collector.observe(snapshot, 0.0)
            context = ControlContext.from_signals(self.sim.signals, self.settings.layout)
            self.tracker.attach(context)
            if self.controller is not None:
                self.controller.reset()
                self.controller.attach(context)
                # The controller owns the lights from t=0 on, always through
                # the safety layer.
                self.sim.signals.take_control(snapshot.time_s)
        except BaseException:
            self.close()
            raise
        self._last_green = snapshot.intersection.signal.phase_name
        self.snapshot = snapshot
        return snapshot

    def step(self) -> SimulationSnapshot:
        sim, snapshot, collector = self.sim, self.snapshot, self.collector
        if sim is None or snapshot is None or collector is None:
            raise RuntimeError("session is not running")
        if self.controller is not None:
            self.controller.on_step(StepContext(snapshot, collector, sim.signals.timings))
            decision = self.controller.decide(snapshot.intersection, snapshot.time_s)
            request = sim.request_phase(decision.phase) if decision.phase is not None else None
            if request is not None:
                self.statuses[request.status.value] += 1
            if decision.fairness_intervention is not None:
                self.fairness_interventions.append(decision.fairness_intervention)
            base = self.controller.base
            priority = self.controller.last_decision
            overridden = priority is not None and priority.active
            if isinstance(base, (LearnedPolicyController, AdaptiveV2)) and (overridden or decision.proposed_action is not None):
                applied = decision.proposed_action
                if decision.fairness_intervention is not None:
                    applied = decision.fairness_intervention.applied_action
                if overridden:
                    applied = int(ActionSpace.action_for_phase(decision.phase)) if decision.phase in (
                        "north-south-green", "east-west-green",
                    ) else None
                adaptive = None
                if isinstance(base, AdaptiveV2):
                    adaptive = base.last_decision_data if not overridden else None
                    if adaptive is not None:
                        applied = adaptive["requested"]
                self.last_policy_decision = PolicyDecisionEvent(
                    snapshot.time_s, base.controller_id, base.model_version, decision.proposed_action, applied,
                    snapshot.intersection.signal.phase_name, decision.phase,
                    request.status.value if request is not None else None,
                    decision.fairness_intervention, overridden, decision.reason, adaptive,
                )
        else:
            self.tracker.update(snapshot.intersection, snapshot.time_s)
        previous_time = snapshot.time_s
        snapshot = sim.step()
        collector.observe(snapshot, snapshot.time_s - previous_time)
        signal = snapshot.intersection.signal
        if signal.kind is PhaseKind.GREEN and signal.phase_name != self._last_green:
            self.switches += 1
            self._last_green = signal.phase_name
        self.snapshot = snapshot
        return snapshot

    def emergency_metrics(self) -> dict:
        return self.tracker.metrics()

    def report(self) -> MetricsReport:
        if self.snapshot is None or self.collector is None:
            raise RuntimeError("session has not been started")
        return self.collector.report(
            self.snapshot, self.emergency_metrics(), time.perf_counter() - self._started
        )

    def close(self) -> None:
        """Close SUMO and the TraCI connection; safe to call more than once."""

        if self.sim is not None:
            self.sim.close()
            self.sim = None

    def __enter__(self) -> ControlledSession:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()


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
    session = ControlledSession(settings, controller, emergency, planned, metrics_config)
    if planned is not None:
        planned_vehicles = len(planned)

    with session:
        snapshot = session.start()
        while snapshot.time_s < duration_s:
            snapshot = session.step()

    emergency_data = session.emergency_metrics()
    report = session.report()
    demand, waiting, queue = report.demand, report.waiting, report.queue
    not_departed = None if planned_vehicles is None else planned_vehicles - snapshot.departed_vehicles
    return RunMetrics(
        controller=session.controller.controller_id if session.controller else SUMO_PROGRAM,
        controller_parameters=session.controller.parameters() if session.controller else {},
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
        green_switches=session.switches,
        request_statuses=dict(session.statuses),
        non_emergency_waiting_person_seconds=waiting.non_emergency_person_waiting_s,
        non_emergency_waiting_vehicle_seconds=waiting.non_emergency_vehicle_waiting_s,
        ambulance_priority=session.priority_on,
        emergency=emergency_data,
        report=report.to_dict(),
        fairness_interventions=[event.to_dict() for event in session.fairness_interventions],
    )
