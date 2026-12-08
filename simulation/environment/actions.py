"""Discrete action space of the two-phase-group intersection.

Action ids are fixed and versioned (``ACTION_SPACE_ID``); a trained model
stores this id and is refused if it does not match.

======  ====================  ==================================================
 id      name                  meaning
======  ====================  ==================================================
 0       keep                  Keep the current green.  A switch that is still
                               queued (waiting for minimum green) is cancelled;
                               a running yellow/all-red transition always
                               completes.  During a transition nothing is
                               requested.
 1       north_south_green     Request the north-south green phase.
 2       east_west_green       Request the east-west green phase.
======  ====================  ==================================================

Requests go through :class:`SafeSignalController`, so minimum green, yellow
and all-red are always enforced; a request may be queued or redirected
instead of taking effect immediately (see the step metadata).
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum, StrEnum

from simulation.adapters.models import PhaseKind, SignalState
from simulation.controllers.base import ControlDecision

ACTION_SPACE_ID = "two_phase_v1"


class Action(IntEnum):
    KEEP = 0
    NORTH_SOUTH_GREEN = 1
    EAST_WEST_GREEN = 2


ACTION_PHASES: dict[Action, str | None] = {
    Action.KEEP: None,
    Action.NORTH_SOUTH_GREEN: "north-south-green",
    Action.EAST_WEST_GREEN: "east-west-green",
}


class InvalidActionPolicy(StrEnum):
    RAISE = "raise"  # ValueError; recommended while developing an agent
    KEEP = "keep"  # treat as KEEP and report it in the step metadata


class InvalidActionError(ValueError):
    pass


@dataclass(frozen=True)
class ActionSpace:
    space_id: str = ACTION_SPACE_ID

    @property
    def n(self) -> int:
        return len(Action)

    def names(self) -> tuple[str, ...]:
        return tuple(action.name.lower() for action in Action)

    def is_valid(self, action: object) -> bool:
        # bool is an int subclass; True/False are not action ids.
        return isinstance(action, int) and not isinstance(action, bool) and 0 <= action < self.n

    def parse(self, action: object, policy: InvalidActionPolicy = InvalidActionPolicy.RAISE) -> tuple[Action, bool]:
        """Return (action, was_valid); invalid input is handled by ``policy``."""

        if self.is_valid(action):
            return Action(action), True  # type: ignore[arg-type]
        if policy is InvalidActionPolicy.RAISE:
            raise InvalidActionError(f"invalid action {action!r}; valid ids are 0..{self.n - 1} {self.names()}")
        return Action.KEEP, False

    @staticmethod
    def action_for_phase(phase: str | None) -> Action:
        for action, name in ACTION_PHASES.items():
            if name == phase and name is not None:
                return action
        return Action.KEEP

    @staticmethod
    def to_decision(action: Action, signal: SignalState) -> ControlDecision:
        """Translate an action into the phase request for the safety layer."""

        if action is Action.KEEP:
            if signal.kind is PhaseKind.GREEN:
                # Re-requesting the active green clears any queued switch.
                return ControlDecision(signal.phase_name, "action keep")
            return ControlDecision.keep("action keep during transition")
        return ControlDecision(ACTION_PHASES[action], f"action {action.name.lower()}")
