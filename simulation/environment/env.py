"""Algorithm-independent, RL-compatible signal control environment.

``TrafficSignalEnv`` reuses the existing pieces unchanged: ``SumoSimulation``
(labelled TraCI connection, so several environments can run side by side),
``SafeSignalController`` (every action is only a request), the B06 ambulance
priority layer and the B07 ``MetricsCollector``.  It has no Gymnasium
dependency; a Gymnasium wrapper can call these methods directly (see
docs/ai_integration.md).

Lifecycle::

    env = TrafficSignalEnv(EnvConfig(scenario_id="rush_hour", observation_profile="human_centric_v1"))
    observation, info = env.reset(seed=42)
    while True:
        result = env.step(action)          # one decision interval (default 5 s)
        if result.terminated or result.truncated:
            break
    report = env.get_metrics()             # B07 MetricsReport
    env.close()

``truncated``: the configured simulation duration has been reached.
``terminated``: natural end before that, i.e. every planned vehicle has
departed and left the network and nobody waits for insertion.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from math import isfinite
from pathlib import Path
from typing import Any, Mapping

from simulation.adapters.models import PhaseKind, SerializableMixin, SimulationSnapshot
from simulation.adapters.traci_adapter import SumoSimulation
from simulation.controllers.base import ControlContext, ControlDecision, FairnessIntervention, StepContext, TrafficController
from simulation.controllers.emergency import EmergencyPriority, EmergencyPriorityConfig, PriorityAwareController
from simulation.controllers.safety import SafetyTimings
from simulation.environment.actions import Action, ActionSpace, InvalidActionPolicy
from simulation.environment.fairness import FairnessConfig, FairnessGuard
from simulation.environment.observation import Observation, build_observation, get_schema
from simulation.environment.signals import RewardSignals, reward_signals
from simulation.metrics.collector import MetricsCollector, MetricsConfig
from simulation.metrics.definitions import DEFAULT_WAITING_THRESHOLD_S
from simulation.metrics.report import MetricsReport
from simulation.scenarios import build_settings, get_scenario, materialize, planned_demand

_EPS = 1e-9


@dataclass(frozen=True)
class EnvConfig:
    scenario_id: str = "balanced_traffic"
    # None keeps the scenario's own duration.
    duration_s: float | None = None
    # Traffic (demand + SUMO) seed used when reset() gets no seed; None keeps
    # the scenario's seed.  Agent/training seeds belong to the training code.
    traffic_seed: int | None = None
    decision_interval_s: float = 5.0
    observation_profile: str = "standard_v1"
    # None: priority off (ambulances are still tracked for the metrics).
    ambulance_priority: EmergencyPriorityConfig | None = None
    timings: SafetyTimings = field(default_factory=SafetyTimings)
    waiting_threshold_s: float = DEFAULT_WAITING_THRESHOLD_S
    invalid_action: InvalidActionPolicy = InvalidActionPolicy.RAISE
    # Extra ScenarioDefinition.with_overrides() arguments (density, bus_share, ...).
    scenario_overrides: Mapping[str, Any] = field(default_factory=dict)
    # Where generated route files go; None uses simulation/scenarios/generated.
    output_dir: Path | None = None
    fairness: FairnessConfig = field(default_factory=FairnessConfig)
    connect_retry_interval_s: float | None = None

    def __post_init__(self) -> None:
        if not isfinite(self.decision_interval_s) or self.decision_interval_s <= 0:
            raise ValueError("decision_interval_s must be finite and > 0")
        if self.connect_retry_interval_s is not None and not 0.01 <= self.connect_retry_interval_s <= 1:
            raise ValueError("connect_retry_interval_s must be within [0.01, 1]")
        object.__setattr__(self, "invalid_action", InvalidActionPolicy(self.invalid_action))
        get_schema(self.observation_profile)  # validates the profile


@dataclass(frozen=True)
class StepMetadata(SerializableMixin):
    time_s: float
    steps_advanced: int
    requested_action: Any
    action_valid: bool
    # What was actually sent to the safety layer at the decision point.
    applied_action: int
    applied_action_name: str
    requested_phase: str | None
    request_status: str | None
    # Ambulance priority replaced the agent's control for part of the interval;
    # if it was already active at the decision point, ``applied_action`` is
    # the priority phase instead of the agent's action.
    emergency_override: bool
    emergency_override_at_decision: bool
    emergency_vehicle: str | None
    signal_before: dict[str, Any]
    signal_after: dict[str, Any]
    fairness_intervention: FairnessIntervention | None = None


@dataclass(frozen=True)
class StepResult:
    observation: Observation
    signals: RewardSignals
    terminated: bool
    truncated: bool
    info: StepMetadata


class _AgentController(TrafficController):
    """Forwards one externally chosen decision; everything else is 'keep'."""

    controller_id = "external_agent"

    def __init__(self, fairness: FairnessConfig) -> None:
        super().__init__()
        self.fairness = FairnessGuard(fairness)
        self.pending: Action | None = None

    def attach(self, context: ControlContext) -> None:
        self.fairness.attach(context)

    def observe(self, observation, now: float) -> None:
        self.fairness.observe(observation, now)

    def decide(self, observation, now: float) -> ControlDecision:
        self.observe(observation, now)
        action, self.pending = self.pending, None
        if action is None:
            return ControlDecision.keep("no agent decision this step")
        return self.fairness.decide(action, observation, now)


def _signal_dict(snapshot: SimulationSnapshot) -> dict[str, Any]:
    signal = snapshot.intersection.signal
    return {
        "kind": signal.kind.value, "phase": signal.phase_name, "elapsed_s": signal.elapsed_s,
        "pending_phase_index": signal.pending_phase_index, "target_phase_index": signal.target_phase_index,
    }


class TrafficSignalEnv:
    def __init__(self, config: EnvConfig | None = None) -> None:
        self.config = config or EnvConfig()
        self.schema = get_schema(self.config.observation_profile)
        self.action_space = ActionSpace()
        self._sim: SumoSimulation | None = None
        self._done = True

    # -- lifecycle ------------------------------------------------------------

    def reset(self, seed: int | None = None) -> tuple[Observation, dict[str, Any]]:
        """Start a fresh episode; all simulation, metric, controller, ambulance
        and timer state is rebuilt from scratch."""

        self.close()
        config = self.config
        traffic_seed = seed if seed is not None else config.traffic_seed
        overrides: dict[str, Any] = dict(config.scenario_overrides)
        if traffic_seed is not None:
            overrides["seed"] = traffic_seed
        if config.duration_s is not None:
            overrides["duration_s"] = config.duration_s
        scenario = get_scenario(config.scenario_id).with_overrides(**overrides)
        files = materialize(scenario, config.output_dir)
        settings = build_settings(
            scenario, config.output_dir, timings=config.timings,
            connect_retry_interval_s=config.connect_retry_interval_s,
        )

        sim = SumoSimulation(settings)
        try:
            snapshot = sim.start()
            self._planned = planned_demand(scenario)
            self._collector = MetricsCollector(
                tuple(snapshot.intersection.approaches), MetricsConfig(config.waiting_threshold_s), self._planned
            )
            self._collector.observe(snapshot, 0.0)
            self._tracker = EmergencyPriority(config.ambulance_priority or EmergencyPriorityConfig(enabled=False))
            self._agent = _AgentController(config.fairness)
            self._controller = PriorityAwareController(self._agent, self._tracker)
            self._controller.reset()
            self._controller.attach(ControlContext.from_signals(sim.signals, settings.layout))
            sim.signals.take_control(snapshot.time_s)
        except BaseException:
            sim.close()
            raise
        self._sim, self._snapshot, self._done = sim, snapshot, False
        self._duration = scenario.duration_s
        self._timings = settings.timings
        info = {
            "scenario_id": scenario.scenario_id,
            "traffic_seed": scenario.seed,
            "duration_s": scenario.duration_s,
            "demand_fingerprint": files.fingerprint,
            "planned_vehicles": len(self._planned),
            "observation_profile": self.schema.profile,
            "observation_schema_id": self.schema.schema_id,
            "observation_size": self.schema.size,
            "action_space_id": self.action_space.space_id,
            "decision_interval_s": config.decision_interval_s,
            "ambulance_priority": config.ambulance_priority is not None and config.ambulance_priority.enabled,
            "fairness": asdict(config.fairness),
        }
        return self.get_observation(), info

    def step(self, action: object) -> StepResult:
        """Apply one action and advance one decision interval."""

        if self._sim is None or self._done:
            raise RuntimeError("no active episode; call reset() first")
        sim, collector = self._sim, self._collector
        parsed, valid = self.action_space.parse(action, self.config.invalid_action)

        before = collector.totals()
        throughput = self._snapshot.intersection.throughput
        crossed_before = (throughput.vehicles_total, throughput.passengers_total)
        signal_before = _signal_dict(self._snapshot)
        last_green = self._snapshot.intersection.signal.phase_name.split(":")[0]

        self._agent.pending = parsed
        end_time = min(self._snapshot.time_s + self.config.decision_interval_s, self._duration)
        first = True
        sent_phase: str | None = None
        status: str | None = None
        override = override_at_decision = False
        fairness_intervention = None
        switches = steps = 0
        terminated = False

        while self._snapshot.time_s < end_time - _EPS:
            decision = self._controller.decide(self._snapshot.intersection, self._snapshot.time_s)
            emergency = self._controller.last_decision
            active = bool(emergency and emergency.active)
            override = override or active
            if first:
                override_at_decision = active
                fairness_intervention = decision.fairness_intervention
            if decision.phase is not None:
                result = sim.request_phase(decision.phase)
                if first:
                    sent_phase, status = decision.phase, result.status.value
            # An action the priority layer displaced is dropped, not delayed.
            self._agent.pending = None
            first = False

            previous = self._snapshot.time_s
            self._snapshot = sim.step()
            collector.observe(self._snapshot, self._snapshot.time_s - previous)
            steps += 1
            signal = self._snapshot.intersection.signal
            if signal.kind is PhaseKind.GREEN and signal.phase_name != last_green:
                switches += 1
                last_green = signal.phase_name
            if self._natural_end():
                terminated = True
                break

        truncated = not terminated and self._snapshot.time_s >= self._duration - _EPS
        self._done = terminated or truncated
        applied = parsed
        if override_at_decision:
            applied = self.action_space.action_for_phase(sent_phase)
        elif fairness_intervention is not None:
            applied = Action(fairness_intervention.applied_action)
        info = StepMetadata(
            time_s=self._snapshot.time_s,
            steps_advanced=steps,
            requested_action=action,
            action_valid=valid,
            applied_action=int(applied),
            applied_action_name=applied.name.lower(),
            requested_phase=sent_phase,
            request_status=status,
            emergency_override=override,
            emergency_override_at_decision=override_at_decision,
            emergency_vehicle=self._tracker.active_vehicle,
            signal_before=signal_before,
            signal_after=_signal_dict(self._snapshot),
            fairness_intervention=fairness_intervention,
        )
        signals = reward_signals(
            before, collector.totals(), crossed_before, self._snapshot,
            green_switches=switches, emergency_vehicle=self._tracker.active_vehicle, emergency_override=override,
            waiting_threshold_s=collector.config.waiting_threshold_s,
        )
        return StepResult(self.get_observation(), signals, terminated, truncated, info)

    def get_observation(self) -> Observation:
        if self._sim is None:
            raise RuntimeError("no active episode; call reset() first")
        context = StepContext(self._snapshot, self._collector, self._timings, self._tracker.active_vehicle)
        return build_observation(self.schema, context)

    def get_metrics(self) -> MetricsReport:
        """B07 report of the episode so far (or of the finished episode)."""

        if self._sim is None:
            raise RuntimeError("no active episode; call reset() first")
        return self._collector.report(self._snapshot, self._tracker.metrics())

    def close(self) -> None:
        if self._sim is not None:
            self._sim.close()
            self._sim = None
        self._done = True

    def __enter__(self) -> TrafficSignalEnv:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    @property
    def done(self) -> bool:
        return self._done

    def _natural_end(self) -> bool:
        snapshot = self._snapshot
        return (
            snapshot.departed_vehicles >= len(self._planned)
            and snapshot.active_vehicles == 0
            and not snapshot.pending_vehicle_ids
        )
