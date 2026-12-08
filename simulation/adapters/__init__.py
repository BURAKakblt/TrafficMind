"""SUMO ve TraCI ile iletişim kuracak adaptörler için ayrılmış paket."""

from simulation.adapters.layout import BASIC_INTERSECTION, IntersectionLayout
from simulation.adapters.models import (
    AmbulanceStage,
    AmbulanceState,
    ApproachState,
    ControlMode,
    IntersectionState,
    PhaseKind,
    SignalState,
    SimulationSnapshot,
    ThroughputState,
    VehicleState,
)

# traci_adapter depends on simulation.controllers, which itself imports the
# models above; loading it lazily keeps either package importable first.
_LAZY = {"SimulationNotRunningError", "SimulationSettings", "SumoSimulation", "TraciSignalBackend"}


def __getattr__(name: str):
    if name in _LAZY:
        from simulation.adapters import traci_adapter

        return getattr(traci_adapter, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "AmbulanceStage",
    "AmbulanceState",
    "ApproachState",
    "BASIC_INTERSECTION",
    "ControlMode",
    "IntersectionLayout",
    "IntersectionState",
    "PhaseKind",
    "SignalState",
    "SimulationNotRunningError",
    "SimulationSettings",
    "SimulationSnapshot",
    "SumoSimulation",
    "ThroughputState",
    "TraciSignalBackend",
    "VehicleState",
]
