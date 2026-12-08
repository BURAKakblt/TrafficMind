"""Select signal control algorithms by id.

Future algorithms (e.g. the DQN agents) register here the same way.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Any, Callable, Mapping

from simulation.controllers.base import TrafficController
from simulation.controllers.density_based import DensityBasedConfig, DensityBasedController
from simulation.controllers.fixed_time import FixedTimeConfig, FixedTimeController


class ControllerNotFoundError(KeyError):
    pass


@dataclass(frozen=True)
class ControllerSpec:
    controller_id: str
    description: str
    config_type: type
    factory: Callable[[Any], TrafficController]


CONTROLLERS: dict[str, ControllerSpec] = {
    spec.controller_id: spec
    for spec in (
        ControllerSpec(
            "fixed_time",
            "Sabit zamanlı: KG ve DB sırayla green_s kadar yeşil alır.",
            FixedTimeConfig,
            FixedTimeController,
        ),
        ControllerSpec(
            "density_based",
            "Araç yoğunluğu tabanlı: kuyruk ve araç sayısı yüksek gruba öncelik.",
            DensityBasedConfig,
            DensityBasedController,
        ),
    )
}


def controller_ids() -> tuple[str, ...]:
    return tuple(CONTROLLERS)


def _parse(value: Any, default: Any) -> Any:
    if isinstance(default, tuple):
        if isinstance(value, str):
            return tuple(float(part) for part in value.split(","))
        return tuple(value) if isinstance(value, (list, tuple)) else (float(value),)
    return float(value)


def create_controller(controller_id: str, params: Mapping[str, Any] | None = None) -> TrafficController:
    """Build a controller; ``params`` may hold strings (e.g. from the CLI)."""

    try:
        spec = CONTROLLERS[controller_id]
    except KeyError:
        raise ControllerNotFoundError(
            f"unknown controller {controller_id!r}; available: {', '.join(CONTROLLERS)}"
        ) from None
    defaults = {f.name: f.default for f in fields(spec.config_type)}
    unknown = set(params or {}) - set(defaults)
    if unknown:
        raise ValueError(f"unknown parameters for {controller_id}: {sorted(unknown)}; valid: {sorted(defaults)}")
    values = {key: _parse(value, defaults[key]) for key, value in (params or {}).items()}
    return spec.factory(spec.config_type(**values))
