"""Common interface for signal control algorithms.

A controller only *observes* (:class:`IntersectionState`) and *proposes* a
green phase (:class:`ControlDecision`).  It never touches TraCI: the runner
forwards proposals to :meth:`SafeSignalController.request_phase`, which keeps
the minimum green, yellow, all-red and conflict rules in force for every
algorithm, including future DQN agents that implement the same interface.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, ClassVar, Sequence

from simulation.adapters.models import IntersectionState, PhaseKind, SerializableMixin


@dataclass(frozen=True)
class PhaseGroup:
    """A green phase of the signal program and the approaches it serves."""

    phase: str
    approaches: tuple[str, ...]


# Green phases of basic_intersection.tll.xml in program order.
DEFAULT_PHASE_GROUPS: tuple[PhaseGroup, ...] = (
    PhaseGroup("north-south-green", ("north", "south")),
    PhaseGroup("east-west-green", ("east", "west")),
)


@dataclass(frozen=True)
class ControlDecision(SerializableMixin):
    # Green phase name to request; None keeps the current signal unchanged.
    phase: str | None
    reason: str

    @classmethod
    def keep(cls, reason: str) -> ControlDecision:
        return cls(None, reason)


class TrafficController(ABC):
    """Base class; subclasses set ``controller_id`` and implement ``decide``."""

    controller_id: ClassVar[str]

    def __init__(self, phase_groups: Sequence[PhaseGroup] = DEFAULT_PHASE_GROUPS) -> None:
        if len(phase_groups) < 2:
            raise ValueError("a controller needs at least two phase groups")
        names = [group.phase for group in phase_groups]
        if len(set(names)) != len(names):
            raise ValueError(f"duplicate phase groups: {names}")
        self.phase_groups = tuple(phase_groups)

    def reset(self) -> None:
        """Clear per-episode state; called before every run."""

    @abstractmethod
    def decide(self, observation: IntersectionState, now: float) -> ControlDecision:
        """Return the phase to request at simulation time ``now``."""

    def parameters(self) -> dict[str, Any]:
        return {}

    # -- helpers shared by subclasses -------------------------------------

    def active_group(self, observation: IntersectionState) -> int | None:
        """Index of the settled green group, or None during a transition."""

        signal = observation.signal
        if signal.kind is not PhaseKind.GREEN or signal.pending_phase_index is not None:
            return None
        for index, group in enumerate(self.phase_groups):
            if group.phase == signal.phase_name:
                return index
        return None
