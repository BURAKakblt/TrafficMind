"""Select signal control algorithms by id.

Four modes are known.  ``fixed_time`` and ``density_based`` run today;
``standard_dqn`` and ``human_centric_dqn`` are registered as *unavailable*
until a trained model and its controller are plugged in.  Selecting an
unavailable mode raises :class:`ControllerUnavailableError`; nothing ever
falls back to another algorithm silently.

Adding a controller (e.g. Sude's DQN)::

    register_controller(ControllerSpec(
        controller_id="standard_dqn", display_name="Standard DQN", description="...",
        config_type=LearnedControllerConfig, factory=my_factory,
    ), replace=True)

Put that call in a module and list it in the ``TRAFFICMIND_CONTROLLER_MODULES``
environment variable (comma-separated module names).  The registry imports
those modules when it is first imported, so the registration also exists in
the child processes the experiment runner starts.
"""

from __future__ import annotations

import importlib
import os
from dataclasses import MISSING, dataclass, fields
from typing import Any, Callable, Mapping

from simulation.controllers.base import TrafficController
from simulation.controllers.density_based import DensityBasedConfig, DensityBasedController
from simulation.controllers.fixed_time import FixedTimeConfig, FixedTimeController
from simulation.controllers.learned import LearnedControllerConfig


class ControllerNotFoundError(KeyError):
    pass


class ControllerUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class ControllerSpec:
    controller_id: str
    display_name: str
    description: str
    config_type: type
    factory: Callable[[Any], TrafficController]
    available: bool = True
    unavailable_reason: str | None = None

    def parameters(self) -> dict[str, Any]:
        """Parameter names with their defaults (from the config dataclass)."""

        return {
            f.name: (None if f.default is MISSING else f.default)
            for f in fields(self.config_type)
        }

    def describe(self) -> dict[str, Any]:
        return {
            "controller_id": self.controller_id,
            "display_name": self.display_name,
            "description": self.description,
            "available": self.available,
            "unavailable_reason": self.unavailable_reason,
            "parameters": self.parameters(),
        }


def _not_available(controller_id: str) -> Callable[[Any], TrafficController]:
    def factory(config: Any) -> TrafficController:
        raise ControllerUnavailableError(f"controller {controller_id!r} is not available")
    return factory


_DQN_REASON = (
    "not implemented yet: the DQN controller and a trained model must be registered "
    "(see docs/ai_integration.md)"
)

CONTROLLERS: dict[str, ControllerSpec] = {}


def register_controller(spec: ControllerSpec, replace: bool = False) -> None:
    if spec.controller_id in CONTROLLERS and not replace:
        raise ValueError(f"controller {spec.controller_id!r} is already registered; pass replace=True")
    CONTROLLERS[spec.controller_id] = spec


for _spec in (
    ControllerSpec("fixed_time", "Fixed-Time",
                   "Sabit zamanlı: KG ve DB sırayla green_s kadar yeşil alır.",
                   FixedTimeConfig, FixedTimeController),
    ControllerSpec("density_based", "Density-Based",
                   "Araç yoğunluğu tabanlı: kuyruk ve araç sayısı yüksek gruba öncelik.",
                   DensityBasedConfig, DensityBasedController),
    ControllerSpec("standard_dqn", "Standard DQN",
                   "Araç odaklı DQN (gözlem profili standard_v1).",
                   LearnedControllerConfig, _not_available("standard_dqn"), False, _DQN_REASON),
    ControllerSpec("human_centric_dqn", "Human-Centric DQN",
                   "İnsan odaklı DQN (gözlem profili human_centric_v1).",
                   LearnedControllerConfig, _not_available("human_centric_dqn"), False, _DQN_REASON),
):
    register_controller(_spec)


PLUGIN_ENV = "TRAFFICMIND_CONTROLLER_MODULES"


def load_plugins(modules: str | None = None) -> list[str]:
    """Import controller registration modules (default: from the environment)."""

    names = [m.strip() for m in (os.environ.get(PLUGIN_ENV, "") if modules is None else modules).split(",") if m.strip()]
    for name in names:
        try:
            importlib.import_module(name)
        except ImportError as exc:
            raise ImportError(f"controller plugin module {name!r} (from {PLUGIN_ENV}) failed to import: {exc}") from exc
    return names


def controller_ids(include_unavailable: bool = False) -> tuple[str, ...]:
    return tuple(cid for cid, spec in CONTROLLERS.items() if include_unavailable or spec.available)


def describe_controllers() -> list[dict[str, Any]]:
    return [spec.describe() for spec in CONTROLLERS.values()]


def get_spec(controller_id: str) -> ControllerSpec:
    try:
        return CONTROLLERS[controller_id]
    except KeyError:
        raise ControllerNotFoundError(
            f"unknown controller {controller_id!r}; available: {', '.join(CONTROLLERS)}"
        ) from None


def _parse(value: Any, default: Any) -> Any:
    if isinstance(default, tuple):
        if isinstance(value, str):
            return tuple(float(part) for part in value.split(","))
        return tuple(value) if isinstance(value, (list, tuple)) else (float(value),)
    if isinstance(default, str):
        return str(value)
    if default is None:
        return None if value in (None, "", "none", "None") else float(value)
    return float(value)


def create_controller(controller_id: str, params: Mapping[str, Any] | None = None) -> TrafficController:
    """Build a controller; ``params`` may hold strings (e.g. from the CLI)."""

    spec = get_spec(controller_id)
    if not spec.available:
        raise ControllerUnavailableError(
            f"controller {controller_id!r} ({spec.display_name}) is unavailable: {spec.unavailable_reason}"
        )
    defaults = spec.parameters()
    unknown = set(params or {}) - set(defaults)
    if unknown:
        raise ValueError(f"unknown parameters for {controller_id}: {sorted(unknown)}; valid: {sorted(defaults)}")
    values = {key: _parse(value, defaults[key]) for key, value in (params or {}).items()}
    return spec.factory(spec.config_type(**values))


load_plugins()
