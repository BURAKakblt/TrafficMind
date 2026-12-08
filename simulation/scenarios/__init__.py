"""B04 traffic scenarios: definitions, central registry and demand generation.

The XML files in this directory are the B02 base scenario; the Python modules
generate reproducible demand for the registered scenarios.
"""

from simulation.scenarios.definitions import (
    AmbulanceEvent,
    ApproachDemand,
    ScenarioDefinition,
    ScenarioValidationError,
    TurnRatios,
)
from simulation.scenarios.generator import ScenarioFiles, build_settings, generate_vehicles, materialize, planned_demand
from simulation.scenarios.registry import (
    DEFAULT_REGISTRY,
    ScenarioNotFoundError,
    ScenarioRegistry,
    get_scenario,
    scenario_ids,
)

__all__ = [
    "AmbulanceEvent",
    "ApproachDemand",
    "DEFAULT_REGISTRY",
    "ScenarioDefinition",
    "ScenarioFiles",
    "ScenarioNotFoundError",
    "ScenarioRegistry",
    "ScenarioValidationError",
    "TurnRatios",
    "build_settings",
    "generate_vehicles",
    "get_scenario",
    "materialize",
    "planned_demand",
    "scenario_ids",
]
