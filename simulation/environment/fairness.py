"""Protect continuously waiting phase groups using ordinary phase requests."""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import isfinite

from simulation.adapters.models import IntersectionState, PhaseKind
from simulation.controllers.base import (
    DEFAULT_PHASE_GROUPS,
    ControlContext,
    ControlDecision,
    FairnessIntervention,
)
from simulation.environment.actions import Action, ActionSpace
from simulation.metrics.definitions import DEFAULT_WAITING_THRESHOLD_S


@dataclass(frozen=True)
class FairnessConfig:
    enabled: bool = False
    max_unserved_s: float = DEFAULT_WAITING_THRESHOLD_S

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("fairness enabled must be a boolean")
        if (isinstance(self.max_unserved_s, bool) or not isinstance(self.max_unserved_s, (int, float))
                or not isfinite(self.max_unserved_s) or self.max_unserved_s <= 0):
            raise ValueError("max_unserved_s must be finite and > 0")


class FairnessGuard:
    """Track queued groups every SUMO tick and intervene at policy decisions."""

    def __init__(self, config: FairnessConfig) -> None:
        self.config = config
        self._action_space = ActionSpace()
        self._phase_by_index: dict[int, str] = {}
        self.reset()

    def reset(self) -> None:
        self._waiting_since: dict[str, float] = {}

    def attach(self, context: ControlContext) -> None:
        self._phase_by_index = {phase.index: phase.name for phase in context.green_phases}

    def observe(self, observation: IntersectionState, now: float) -> None:
        if not self.config.enabled:
            return
        signal = observation.signal
        green = signal.phase_name if signal.kind is PhaseKind.GREEN else None
        for group in DEFAULT_PHASE_GROUPS:
            if group.phase != green and any(observation.approaches[name].queue_vehicles for name in group.approaches):
                self._waiting_since.setdefault(group.phase, now)
            else:
                self._waiting_since.pop(group.phase, None)

    def decide(self, action: Action, observation: IntersectionState, now: float) -> ControlDecision:
        signal = observation.signal
        proposed = self._action_space.to_decision(action, signal)
        overdue = {
            group.phase: now - self._waiting_since[group.phase]
            for group in DEFAULT_PHASE_GROUPS
            if group.phase in self._waiting_since and now - self._waiting_since[group.phase] >= self.config.max_unserved_s
        }
        if not overdue:
            return proposed

        if signal.kind is PhaseKind.GREEN:
            # Program order breaks ties. Avoid a duplicate intervention if the policy already requests this phase.
            target = max(overdue, key=overdue.__getitem__)
            if proposed.phase == target:
                return proposed
            applied = self._action_space.action_for_phase(target)
            reason = "queued_group_unserved"
        else:
            # Let clearance finish. Keep its overdue target if the policy tries to redirect it.
            target = None if signal.target_phase_index is None else self._phase_by_index.get(signal.target_phase_index)
            if target is None or target not in overdue or proposed.phase in (None, target):
                return proposed
            applied = Action.KEEP
            reason = "preserve_overdue_clearance_target"

        decision = self._action_space.to_decision(applied, signal)
        event = FairnessIntervention(now, reason, target, overdue[target], int(action), int(applied))
        return replace(decision, reason=reason, fairness_intervention=event)
