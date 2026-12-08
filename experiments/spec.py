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
    # Seed of the agent's training run (recorded for learned controllers).
    # The traffic seed is ``seed``; the two are deliberately separate.
    training_seed: int | None = None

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
    controller_params: dict[str, dict[str, Any]] | None = None,
    training_seed: int | None = None,
) -> list[ExperimentSpec]:
    """Seed-major order inside each scenario, so the controllers of one
    scenario/seed pair run next to each other on the same demand.

    ``controller_params`` maps a controller id to its parameters (e.g. the
    ``model_dir`` of a learned controller)."""

    params = controller_params or {}
    return [
        ExperimentSpec(scenario, controller, seed, duration_s, priority,
                       controller_params=dict(params.get(controller, {})),
                       waiting_threshold_s=waiting_threshold_s, training_seed=training_seed)
        for scenario, seed, priority, controller in product(scenarios, seeds, priority_modes, controllers)
    ]
