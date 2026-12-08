"""Experiment definitions and grid expansion."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from itertools import product
from typing import Any, Iterable

from simulation.metrics.definitions import DEFAULT_WAITING_THRESHOLD_S


@dataclass(frozen=True)
class ExperimentSpec:
    scenario_id: str
    controller_id: str
    seed: int
    duration_s: float
    ambulance_priority: bool = False
    controller_params: dict[str, Any] = field(default_factory=dict)
    # EmergencyPriorityConfig fields; None uses its defaults.
    priority_config: dict[str, Any] | None = None
    waiting_threshold_s: float = DEFAULT_WAITING_THRESHOLD_S

    @property
    def experiment_id(self) -> str:
        """Unique within a group: one run per scenario/controller/priority/seed/duration."""

        priority = "amb_on" if self.ambulance_priority else "amb_off"
        return f"{self.scenario_id}.{self.controller_id}.{priority}.seed{self.seed}.d{self.duration_s:g}"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ExperimentSpec:
        return cls(**data)


def expand_grid(
    scenarios: Iterable[str],
    controllers: Iterable[str],
    seeds: Iterable[int],
    duration_s: float,
    priority_modes: Iterable[bool] = (False,),
    waiting_threshold_s: float = DEFAULT_WAITING_THRESHOLD_S,
) -> list[ExperimentSpec]:
    """Seed-major order inside each scenario, so the controllers of one
    scenario/seed pair run next to each other on the same demand."""

    return [
        ExperimentSpec(scenario, controller, seed, duration_s, priority, waiting_threshold_s=waiting_threshold_s)
        for scenario, seed, priority, controller in product(scenarios, seeds, priority_modes, controllers)
    ]
