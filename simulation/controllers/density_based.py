"""Vehicle-density control: the busier phase group gets priority.

This is the vehicle-centric reference algorithm: it deliberately ignores
passenger counts.

Decision formula
----------------
For each phase group ``g`` (e.g. north-south) the demand score is::

    score(g) = sum over approaches a in g of
               queue_weight  * queued_vehicles(a)
             + moving_weight * (vehicles(a) - queued_vehicles(a))

``queued`` vehicles are slower than 0.1 m/s on the approach edge; ``vehicles``
are all vehicles on the approach edge.

Decision rules
--------------
The controller decides only every ``decision_interval_s`` seconds and only
while a green is settled (never during yellow/all-red).  At a decision point,
with ``active`` the current green group and ``elapsed`` its green time:

1. ``elapsed < min_green_s``: keep.
2. Fairness: a red group that has vehicles and has not been green for at
   least ``max_red_s`` gets green (longest-red first).
3. ``elapsed >= max_green_s`` and another group has vehicles: switch to the
   other group with the highest score.
4. The active group has no vehicles and another group has: switch.
5. Switch when ``score(best other) > score(active) + switch_margin``.
6. Otherwise keep.

Ties are deterministic: an equal score never displaces the active group, and
among other groups the one that follows the active group in program order
wins.  ``switch_margin`` (hysteresis) plus the decision interval prevent
frequent flip-flopping; the safety layer still enforces its own minimum
green, yellow and all-red.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any, Sequence

from simulation.adapters.models import IntersectionState
from simulation.controllers.base import DEFAULT_PHASE_GROUPS, ControlDecision, PhaseGroup, TrafficController
from simulation.controllers.safety import MIN_GREEN_FLOOR_S


@dataclass(frozen=True)
class DensityBasedConfig:
    min_green_s: float = 10.0
    max_green_s: float = 60.0
    decision_interval_s: float = 5.0
    queue_weight: float = 1.0
    moving_weight: float = 0.5
    # Extra score the competing group needs before a switch (hysteresis).
    switch_margin: float = 2.0
    # Starvation guard for red groups with vehicles.  In a two-group program
    # max_green_s already bounds the red time (60 + 6 s clearance), so this
    # mainly matters for larger max_green_s values or more phase groups.
    max_red_s: float = 90.0

    def __post_init__(self) -> None:
        for name, value in asdict(self).items():
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be a finite, non-negative number: {value}")
        if self.min_green_s < MIN_GREEN_FLOOR_S:
            raise ValueError(f"min_green_s must be >= {MIN_GREEN_FLOOR_S}")
        if self.max_green_s <= self.min_green_s:
            raise ValueError("max_green_s must be greater than min_green_s")
        if self.decision_interval_s <= 0:
            raise ValueError("decision_interval_s must be > 0")
        if self.queue_weight <= 0:
            raise ValueError("queue_weight must be > 0")
        if self.max_red_s <= self.min_green_s:
            raise ValueError("max_red_s must be greater than min_green_s")


class DensityBasedController(TrafficController):
    controller_id = "density_based"

    def __init__(self, config: DensityBasedConfig | None = None, phase_groups: Sequence[PhaseGroup] = DEFAULT_PHASE_GROUPS) -> None:
        super().__init__(phase_groups)
        self.config = config or DensityBasedConfig()
        self.reset()

    def reset(self) -> None:
        self._last_decision: float | None = None
        # Last time each group was seen green; start of the run counts as 0.
        self._last_green = [0.0] * len(self.phase_groups)

    def score(self, observation: IntersectionState, group: PhaseGroup) -> float:
        total = 0.0
        for approach in group.approaches:
            state = observation.approaches[approach]
            moving = state.vehicle_count - state.queue_vehicles
            total += self.config.queue_weight * state.queue_vehicles + self.config.moving_weight * moving
        return total

    def observe(self, observation: IntersectionState, now: float) -> None:
        # Keeps red-time bookkeeping correct while another layer is in charge.
        active = self.active_group(observation)
        if active is not None:
            self._last_green[active] = now

    def decide(self, observation: IntersectionState, now: float) -> ControlDecision:
        self.observe(observation, now)
        active = self.active_group(observation)
        if active is None:
            return ControlDecision.keep("transition in progress")

        cfg = self.config
        if self._last_decision is not None and now - self._last_decision < cfg.decision_interval_s:
            return ControlDecision.keep("between decision points")
        self._last_decision = now

        elapsed = observation.signal.elapsed_s
        if elapsed < cfg.min_green_s:
            return ControlDecision.keep("minimum green")

        count = len(self.phase_groups)
        # Program order after the active group decides ties deterministically.
        others = [(active + offset) % count for offset in range(1, count)]
        scores = [self.score(observation, group) for group in self.phase_groups]
        vehicles = [
            sum(observation.approaches[a].vehicle_count for a in group.approaches) for group in self.phase_groups
        ]
        waiting = [i for i in others if vehicles[i] > 0]
        if not waiting:
            return ControlDecision.keep("no competing vehicles")
        best = max(waiting, key=lambda i: (scores[i], -others.index(i)))
        summary = f"scores={[round(s, 2) for s in scores]}"

        starved = [i for i in waiting if now - self._last_green[i] >= cfg.max_red_s]
        if starved:
            target = max(starved, key=lambda i: (now - self._last_green[i], -others.index(i)))
            return ControlDecision(self.phase_groups[target].phase, f"max red reached; {summary}")
        if elapsed >= cfg.max_green_s:
            return ControlDecision(self.phase_groups[best].phase, f"max green reached; {summary}")
        if vehicles[active] == 0:
            return ControlDecision(self.phase_groups[best].phase, f"active group empty; {summary}")
        if scores[best] > scores[active] + cfg.switch_margin:
            return ControlDecision(self.phase_groups[best].phase, f"higher density; {summary}")
        return ControlDecision.keep(f"active group keeps priority; {summary}")

    def parameters(self) -> dict[str, Any]:
        return asdict(self.config)
