"""Opt-in V2 research controllers for the basic two-phase intersection."""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from math import isfinite

from simulation.adapters.models import IntersectionState, PhaseKind
from simulation.controllers.base import ControlContext, ControlDecision, FairnessIntervention, StepContext, TrafficController
from simulation.environment.actions import ActionSpace
from simulation.metrics.definitions import is_halting


@dataclass(frozen=True)
class QueueRisk:
    vehicles: int = 0
    stopped: int = 0
    people: int = 0
    max_wait: float = 0
    consecutive: float = 0
    p95_wait: float = 0
    over60: int = 0
    over90: int = 0
    over120: int = 0
    age: float = 0
    ready: float = 0


def queue_risks(context: StepContext, groups) -> tuple[QueueRisk, ...]:
    by_group = {a: i for i, group in enumerate(groups) for a in group.approaches}
    incoming = [[] for _ in groups]
    for vehicle in context.snapshot.vehicles:
        if vehicle.approach in by_group:
            incoming[by_group[vehicle.approach]].append(vehicle)
    result = []
    for vehicles in incoming:
        stopped = [v for v in vehicles if is_halting(v.speed_mps)]
        ages = sorted(context.collector.waiting_of(v.vehicle_id) for v in stopped)
        index = max(0, (95 * len(ages) + 99) // 100 - 1)
        result.append(QueueRisk(len(vehicles), len(stopped), sum(v.passengers for v in vehicles),
                                max(ages, default=0), max((v.waiting_time_s for v in stopped), default=0),
                                ages[index] if ages else 0,
                                sum(a > 60 for a in ages), sum(a > 90 for a in ages), sum(a > 120 for a in ages),
                                sum(min(a, 180) / 90 for a in ages),
                                sum(v.lane_position_m >= 70 for v in vehicles)))
    return tuple(result)


@dataclass(frozen=True)
class ApproachPressureConfig:
    passenger_weight: float = 0
    age_weight: float = 0
    hysteresis: float = 1.0
    minimum_service_s: float = 10
    max_red_s: float = 55
    moving_weight: float = .65

    def __post_init__(self):
        if any(not isfinite(value) or value < 0 for value in asdict(self).values()):
            raise ValueError("pressure parameters must be finite and nonnegative")


@dataclass(frozen=True)
class VehicleFairnessConfig:
    threshold_s: float = 75
    minimum_service_s: float = 12
    cooldown_s: float = 15
    margin_s: float = 12

    def __post_init__(self):
        if self.threshold_s <= 0 or any(not isfinite(value) or value < 0 for value in asdict(self).values()):
            raise ValueError("fairness threshold must be positive and all parameters finite and nonnegative")


class ApproachPressure(TrafficController):
    controller_id = "v2_approach_pressure"

    def __init__(self, config: ApproachPressureConfig):
        super().__init__()
        self.config = config
        self.reset()

    def reset(self):
        self._context = None
        self.risks = (QueueRisk(), QueueRisk())
        self.red_since = {}

    def on_step(self, context: StepContext):
        self._context = context
        snapshot = context.snapshot
        for i, group in enumerate(self.phase_groups):
            green = snapshot.intersection.signal.kind is PhaseKind.GREEN and snapshot.intersection.signal.phase_name == group.phase
            queued = any(snapshot.intersection.approaches[a].queue_vehicles for a in group.approaches)
            if green or not queued:
                self.red_since.pop(i, None)
            else:
                self.red_since.setdefault(i, snapshot.time_s)

    def scores(self, risks: tuple[QueueRisk, ...]) -> list[float]:
        cfg = self.config
        return [
            r.stopped + cfg.moving_weight * (r.vehicles - r.stopped)
            + cfg.passenger_weight * max(0, r.people - r.vehicles) / 15
            + cfg.age_weight * r.age
            for r in risks
        ]

    def decide(self, observation: IntersectionState, now: float) -> ControlDecision:
        active = self.active_group(observation)
        if active is None:
            return ControlDecision.keep("complete signal clearance")
        self.risks = queue_risks(self._context, self.phase_groups)
        scores = self.scores(self.risks)
        other = 1 - active
        cfg = self.config
        if observation.signal.elapsed_s < max(self._context.timings.min_green_s, cfg.minimum_service_s):
            return ControlDecision.keep("minimum service")
        if other in self.red_since and now - self.red_since[other] >= cfg.max_red_s:
            return ControlDecision(self.phase_groups[other].phase, "red queue service protection")
        if scores[other] > scores[active] + cfg.hysteresis:
            return ControlDecision(self.phase_groups[other].phase, "higher approach pressure")
        return ControlDecision.keep("continue service")

    def parameters(self):
        return asdict(self.config)


class AdaptiveV2(TrafficController):
    """Run a learned subpolicy under an optional causal pressure selector or shield."""

    controller_id = "v2_adaptive_rl"
    model_version = "trafficmind-v2-hybrid-r1"

    def __init__(self, policy: TrafficController, pressure: ApproachPressure, mode: str,
                 fairness: VehicleFairnessConfig | None = None, threshold: float = .58):
        super().__init__()
        if mode not in {"vehicle_shield", "selector", "arbitration", "residual", "pressure_rl"}:
            raise ValueError(f"unknown adaptive mode {mode!r}")
        if not 0 < threshold < 1:
            raise ValueError("queue imbalance threshold must be within (0,1)")
        self.policy, self.pressure = policy, pressure
        self.mode, self.fairness, self.threshold = mode, fairness, threshold
        self.card = getattr(policy, "card", None)
        self.reset()

    def reset(self):
        self.policy.reset()
        self.pressure.reset()
        self.context = None
        self.strategy = "rl"
        self.strategy_since = 0
        self.intervened_at = float("-inf")
        self.transitions: list[dict] = []
        self.effective_transitions: list[dict] = []
        self.decisions: list[dict] = []
        self.last_decision_data: dict | None = None

    def attach(self, context: ControlContext):
        self.policy.attach(context)
        self.pressure.attach(context)

    def on_step(self, context: StepContext):
        self.policy.on_step(context)
        self.pressure.on_step(context)
        self.context = context

    def observe(self, observation, now):
        self.policy.observe(observation, now)

    def decide(self, observation, now) -> ControlDecision:
        proposed = self.policy.decide(observation, now)
        if proposed.proposed_action is None:
            return proposed if self.strategy == "rl" else ControlDecision.keep("between decisions")
        risks = queue_risks(self.context, self.phase_groups)
        counts = [r.vehicles for r in risks]
        imbalance = abs(counts[0] - counts[1]) / max(sum(counts), 1)
        active = self.active_group(observation)
        if self.mode == "selector" and now - self.strategy_since >= 15 and active is not None:
            target = self.strategy
            if imbalance >= self.threshold and sum(counts) >= 5:
                target = "pressure"
            elif imbalance < self.threshold - .15:
                target = "rl"
            if target != self.strategy:
                self.strategy, self.strategy_since = target, now
                self.transitions.append({"time_s": now, "strategy": target, "reason": "approach imbalance",
                                         "imbalance": round(imbalance, 3)})
        decision = proposed
        source = "rl"
        if self.strategy == "pressure" or self.mode in {"arbitration", "residual", "pressure_rl"}:
            pressure = self.pressure.decide(observation, now)
            if self.strategy == "pressure":
                decision = pressure
                source = "pressure"
            elif active is not None and pressure.phase is not None:
                # In arbitration a strong queue imbalance can override; residual keeps RL when
                # its requested group has plausible service and pressure is not dominant.
                other = 1 - active
                margin = self.pressure.scores(risks)[other] - self.pressure.scores(risks)[active]
                if (self.mode == "pressure_rl" or self.mode == "arbitration" and margin > 4) or (
                    self.mode == "residual" and (risks[active].ready == 0 or margin > 7)
                ):
                    decision = pressure
                    source = "pressure"
            elif self.mode == "pressure_rl" and active is not None:
                other = 1 - active
                scores = self.pressure.scores(risks)
                if scores[active] - scores[other] > 2 or observation.signal.elapsed_s < self.pressure.config.minimum_service_s:
                    decision = pressure
                    source = "pressure"
        cfg = self.fairness
        if cfg is not None and active is not None and now - self.intervened_at >= cfg.cooldown_s:
            other = 1 - active
            risk = risks[other]
            target_phase = self.phase_groups[other].phase
            if (observation.signal.elapsed_s >= max(cfg.minimum_service_s, self.context.timings.min_green_s)
                    and risk.max_wait >= cfg.threshold_s and risk.max_wait >= risks[active].max_wait + cfg.margin_s
                    and decision.phase != target_phase):
                self.intervened_at = now
                applied = int(ActionSpace.action_for_phase(target_phase))
                decision = ControlDecision(target_phase, "vehicle_cumulative_wait",
                                           FairnessIntervention(now, "vehicle_cumulative_wait", target_phase,
                                                                risk.max_wait, proposed.proposed_action, applied))
                source = "vehicle_fairness"
        if self.last_decision_data is None or self.last_decision_data["strategy"] != source:
            self.effective_transitions.append({"time_s": now, "strategy": source, "reason": decision.reason})
        self.last_decision_data = {"time_s": now, "strategy": source, "selector": self.strategy,
                                   "reason": decision.reason, "proposed": proposed.proposed_action,
                                   "requested": int(ActionSpace.action_for_phase(decision.phase)),
                                   "vehicle_max_wait_s": max(r.max_wait for r in risks),
                                   "vehicles_over90": sum(r.over90 for r in risks),
                                   "recent_changes": self.effective_transitions[-6:],
                                   "ambulance_priority": False}
        self.decisions.append(self.last_decision_data)
        return replace(decision, proposed_action=proposed.proposed_action)

    def parameters(self):
        return {**self.policy.parameters(), "adaptive_mode": self.mode, "imbalance_threshold": self.threshold,
                "pressure": self.pressure.parameters(), "vehicle_fairness": asdict(self.fairness) if self.fairness else None}
