"""Fixed-time control: phase groups get green in turn for fixed durations.

The controller ignores demand and passengers entirely.  It only asks for the
next group once the current green has lasted ``green_s``; yellow and all-red
are inserted by :class:`SafeSignalController`.  With the defaults (30 s green,
4 s yellow, 2 s all-red) the cycle is the same 72 s as the B02 SUMO program.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Sequence

from simulation.adapters.models import IntersectionState
from simulation.controllers.base import DEFAULT_PHASE_GROUPS, ControlDecision, PhaseGroup, TrafficController
from simulation.controllers.safety import MIN_GREEN_FLOOR_S


_EPS = 1e-6


@dataclass(frozen=True)
class FixedTimeConfig:
    # One green time per phase group (program order), or a single value for all.
    green_s: tuple[float, ...] = (30.0,)

    def __post_init__(self) -> None:
        object.__setattr__(self, "green_s", tuple(float(v) for v in self.green_s))
        if not self.green_s or any(v < MIN_GREEN_FLOOR_S for v in self.green_s):
            raise ValueError(f"green_s values must be >= {MIN_GREEN_FLOOR_S}: {self.green_s}")


class FixedTimeController(TrafficController):
    controller_id = "fixed_time"

    def __init__(self, config: FixedTimeConfig | None = None, phase_groups: Sequence[PhaseGroup] = DEFAULT_PHASE_GROUPS) -> None:
        super().__init__(phase_groups)
        self.config = config or FixedTimeConfig()
        greens = self.config.green_s
        if len(greens) == 1:
            greens = greens * len(self.phase_groups)
        if len(greens) != len(self.phase_groups):
            raise ValueError(f"green_s needs 1 or {len(self.phase_groups)} values, got {len(greens)}")
        self.green_s = greens

    def decide(self, observation: IntersectionState, now: float) -> ControlDecision:
        active = self.active_group(observation)
        if active is None:
            return ControlDecision.keep("transition in progress")
        if observation.signal.elapsed_s + _EPS < self.green_s[active]:
            return ControlDecision.keep("green time not elapsed")
        following = self.phase_groups[(active + 1) % len(self.phase_groups)]
        return ControlDecision(following.phase, f"{self.green_s[active]:g}s green elapsed")

    def parameters(self) -> dict[str, Any]:
        return {**asdict(self.config), "green_s": list(self.green_s)}
