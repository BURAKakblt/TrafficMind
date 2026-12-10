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
from typing import TYPE_CHECKING, Any, ClassVar, Sequence

from simulation.adapters.layout import BASIC_INTERSECTION, IntersectionLayout
from simulation.adapters.models import IntersectionState, PhaseKind, SerializableMixin
from simulation.controllers.safety import GREEN_CHARS, SignalLink, SignalPhase

if TYPE_CHECKING:
    from simulation.adapters.models import SimulationSnapshot
    from simulation.controllers.safety import SafetyTimings
    from simulation.controllers.signal_controller import SafeSignalController
    from simulation.metrics.collector import MetricsCollector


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
class ControlContext:
    """Read-only signal program facts a controller may need at run time."""

    phases: tuple[SignalPhase, ...]
    links: tuple[SignalLink, ...]
    layout: IntersectionLayout = BASIC_INTERSECTION

    @classmethod
    def from_signals(cls, signals: SafeSignalController, layout: IntersectionLayout = BASIC_INTERSECTION) -> ControlContext:
        return cls(tuple(signals.phases), tuple(signals.validator.conflicts.links), layout)

    @property
    def green_phases(self) -> tuple[SignalPhase, ...]:
        return tuple(p for p in self.phases if p.kind is PhaseKind.GREEN)

    def movement_links(self, from_edge: str, to_edge: str | None = None) -> tuple[SignalLink, ...]:
        """Signal links of a movement; all links of ``from_edge`` if ``to_edge`` is None."""

        return tuple(
            link for link in self.links
            if link.from_edge == from_edge and (to_edge is None or link.to_edge == to_edge)
        )

    def serving_phases(self, from_edge: str, to_edge: str | None = None) -> list[tuple[SignalPhase, bool]]:
        """Green phases giving every link of the movement green, as (phase, protected).

        ``protected`` is True when all links are priority green ("G"); a
        lowercase "g" link is permissive and must still yield to conflicts.
        """

        links = self.movement_links(from_edge, to_edge)
        if not links:
            return []
        served = []
        for phase in self.green_phases:
            if all(phase.state[link.index] in GREEN_CHARS for link in links):
                served.append((phase, all(phase.state[link.index] == "G" for link in links)))
        return served


@dataclass(frozen=True)
class StepContext:
    """Everything known after a simulation step, for controllers that need
    more than the intersection state (e.g. learned policies building the
    B08 observation vector).  Read-only by convention."""

    snapshot: SimulationSnapshot
    collector: MetricsCollector
    timings: SafetyTimings
    # Ambulance priority holder as of the last priority update, if any.
    priority_vehicle: str | None = None


@dataclass(frozen=True)
class FairnessIntervention(SerializableMixin):
    time_s: float
    reason: str
    target_phase: str
    unserved_s: float
    proposed_action: int
    applied_action: int


@dataclass(frozen=True)
class ControlDecision(SerializableMixin):
    # Green phase name to request; None keeps the current signal unchanged.
    phase: str | None
    reason: str
    fairness_intervention: FairnessIntervention | None = None
    proposed_action: int | None = None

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

    def attach(self, context: ControlContext) -> None:
        """Receive program facts once the simulation has started."""

    def observe(self, observation: IntersectionState, now: float) -> None:
        """Track state without deciding, e.g. while an override layer such
        as emergency priority is in charge.  Default: nothing to track."""

    def on_step(self, context: StepContext) -> None:
        """Receive the full step context before ``decide``.  Default: ignore."""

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
