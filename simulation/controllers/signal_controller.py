"""Safe traffic-light state machine shared by every future control algorithm.

Algorithms only call :meth:`SafeSignalController.request_phase`.  The
controller decides *when* the switch may happen (minimum green) and *how*
(green -> yellow -> all-red -> green), and validates every state it applies.
It talks to SUMO through the small :class:`SignalBackend` protocol, so it can
be unit-tested without a running simulation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol, Sequence

from simulation.adapters.models import ControlMode, PhaseKind, SerializableMixin, SignalState
from simulation.controllers.safety import (
    ConflictMatrix,
    SafetyTimings,
    SignalPhase,
    SignalSafetyValidator,
    all_red_state,
    yellow_state_for,
)


_EPS = 1e-6


class SignalBackend(Protocol):
    def program_phases(self) -> Sequence[SignalPhase]: ...

    def current_program_phase(self) -> tuple[int, float]:
        """Return the active program phase index and seconds spent in it."""
        ...

    def apply_state(self, state: str) -> None: ...


class RequestStatus(StrEnum):
    ALREADY_ACTIVE = "already_active"
    TRANSITION_STARTED = "transition_started"
    # Accepted, but the current green has not reached the minimum green yet.
    QUEUED = "queued"
    # A transition was already running; it now leads to the new target.
    REDIRECTED = "redirected"
    REJECTED = "rejected"


@dataclass(frozen=True)
class PhaseRequestResult(SerializableMixin):
    status: RequestStatus
    requested_phase: int | str
    target_phase_index: int | None
    earliest_switch_time_s: float | None
    message: str

    @property
    def accepted(self) -> bool:
        return self.status is not RequestStatus.REJECTED


class SafeSignalController:
    def __init__(
        self,
        backend: SignalBackend,
        conflicts: ConflictMatrix,
        tls_id: str,
        timings: SafetyTimings | None = None,
    ) -> None:
        self.backend = backend
        self.tls_id = tls_id
        self.timings = timings or SafetyTimings()
        self.validator = SignalSafetyValidator(conflicts)
        self.phases: tuple[SignalPhase, ...] = tuple(backend.program_phases())
        for phase in self.phases:
            # The SUMO program itself must already be safe before we trust it.
            self.validator.validate(phase.state)
        self.green_phases = tuple(p for p in self.phases if p.kind is PhaseKind.GREEN)
        if not self.green_phases:
            raise ValueError(f"TLS {tls_id!r} program has no green phase")
        self._link_count = conflicts.link_count

        self.mode = ControlMode.SUMO_PROGRAM
        self._kind = PhaseKind.GREEN
        self._green: SignalPhase = self.green_phases[0]
        self._state = self._green.state
        self._stage_started_at = 0.0
        self._target: SignalPhase | None = None
        self._pending: SignalPhase | None = None

    # -- reading -----------------------------------------------------------

    def resolve_phase(self, phase: int | str) -> SignalPhase | None:
        for candidate in self.phases:
            if candidate.index == phase or candidate.name == phase:
                return candidate
        return None

    def current(self, now: float) -> SignalState:
        if self.mode is ControlMode.SUMO_PROGRAM:
            index, elapsed = self.backend.current_program_phase()
            phase = self.phases[index]
            return SignalState(
                tls_id=self.tls_id,
                mode=self.mode,
                kind=phase.kind,
                phase_index=phase.index,
                phase_name=phase.name,
                state=phase.state,
                elapsed_s=round(elapsed, 3),
                duration_s=phase.duration_s,
            )

        duration = {
            PhaseKind.GREEN: None,
            PhaseKind.YELLOW: self.timings.yellow_s,
            PhaseKind.ALL_RED: self.timings.all_red_s,
        }[self._kind]
        name = self._green.name if self._kind is PhaseKind.GREEN else f"{self._green.name}:{self._kind}"
        return SignalState(
            tls_id=self.tls_id,
            mode=self.mode,
            kind=self._kind,
            phase_index=self._green.index,
            phase_name=name,
            state=self._state,
            elapsed_s=round(now - self._stage_started_at, 3),
            duration_s=duration,
            target_phase_index=self._target.index if self._target else None,
            pending_phase_index=self._pending.index if self._pending else None,
        )

    # -- requests ----------------------------------------------------------

    def request_phase(self, phase: int | str, now: float) -> PhaseRequestResult:
        target = self.resolve_phase(phase)
        if target is None or target.kind is not PhaseKind.GREEN:
            greens = [f"{p.index}:{p.name}" for p in self.green_phases]
            return PhaseRequestResult(
                RequestStatus.REJECTED, phase, None, None,
                f"{phase!r} is not a green phase; valid targets: {greens}",
            )

        if self.mode is ControlMode.SUMO_PROGRAM:
            self.take_control(now)

        if self._kind is not PhaseKind.GREEN:
            # Safe: every green is reached only after the all-red clearance.
            self._target = target
            return PhaseRequestResult(
                RequestStatus.REDIRECTED, phase, target.index, self._green_start_eta(),
                "running transition leads to this phase",
            )

        if target == self._green:
            self._pending = None
            return PhaseRequestResult(
                RequestStatus.ALREADY_ACTIVE, phase, target.index, None, "phase is already green"
            )

        self._pending = target
        self.update(now)
        if self._kind is PhaseKind.YELLOW:
            return PhaseRequestResult(
                RequestStatus.TRANSITION_STARTED, phase, target.index, now, "yellow started"
            )
        earliest = self._stage_started_at + self.timings.min_green_s
        return PhaseRequestResult(
            RequestStatus.QUEUED, phase, target.index, earliest,
            "waiting for minimum green time",
        )

    def cancel_pending(self) -> None:
        self._pending = None

    # -- state machine -----------------------------------------------------

    def take_control(self, now: float) -> None:
        """Freeze SUMO's program and continue safely from its current phase."""

        if self.mode is ControlMode.MANAGED:
            return
        index, elapsed = self.backend.current_program_phase()
        phase = self.phases[index]
        self._stage_started_at = now - elapsed
        self.mode = ControlMode.MANAGED
        if phase.kind is PhaseKind.GREEN:
            self._green, self._kind, self._target = phase, PhaseKind.GREEN, None
        else:
            # Mid-clearance: finish it, then continue with the program's
            # next green as SUMO would have done.
            self._green = self._neighbour_green(index, step=-1)
            self._target = self._neighbour_green(index, step=1)
            self._kind = phase.kind
        self._apply(phase.state)

    def update(self, now: float) -> None:
        """Advance timers; call once per simulation step before stepping."""

        if self.mode is not ControlMode.MANAGED:
            return
        elapsed = now - self._stage_started_at + _EPS
        if self._kind is PhaseKind.GREEN:
            if self._pending is not None and elapsed >= self.timings.min_green_s:
                self._target, self._pending = self._pending, None
                self._enter(PhaseKind.YELLOW, yellow_state_for(self._green.state), now)
        elif self._kind is PhaseKind.YELLOW:
            if elapsed >= self.timings.yellow_s:
                self._enter(PhaseKind.ALL_RED, all_red_state(self._link_count), now)
        elif elapsed >= self.timings.all_red_s:
            assert self._target is not None
            self._green, self._target = self._target, None
            self._enter(PhaseKind.GREEN, self._green.state, now)

    def _enter(self, kind: PhaseKind, state: str, now: float) -> None:
        self._apply(state)
        self._kind = kind
        self._stage_started_at = now

    def _apply(self, state: str) -> None:
        self.validator.validate(state)
        self.backend.apply_state(state)
        self._state = state

    def _neighbour_green(self, index: int, step: int) -> SignalPhase:
        count = len(self.phases)
        for offset in range(1, count + 1):
            candidate = self.phases[(index + step * offset) % count]
            if candidate.kind is PhaseKind.GREEN:
                return candidate
        raise ValueError("program has no green phase")

    def _green_start_eta(self) -> float:
        eta = self._stage_started_at + self.timings.all_red_s
        if self._kind is PhaseKind.YELLOW:
            eta += self.timings.yellow_s
        return eta
