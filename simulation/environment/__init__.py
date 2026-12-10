"""B08: algorithm-independent, RL-compatible interface to the simulation.

See docs/simulation_interface.md and docs/ai_integration.md.
"""

from simulation.environment.actions import (
    ACTION_SPACE_ID,
    Action,
    ActionSpace,
    InvalidActionError,
    InvalidActionPolicy,
)
from simulation.environment.env import EnvConfig, StepMetadata, StepResult, TrafficSignalEnv
from simulation.environment.fairness import FairnessConfig
from simulation.environment.observation import (
    HUMAN_CENTRIC_V1,
    PROFILES,
    STANDARD_V1,
    Observation,
    ObservationSchema,
    build_observation,
    get_schema,
)
from simulation.environment.signals import RewardSignals

__all__ = [
    "ACTION_SPACE_ID",
    "Action",
    "ActionSpace",
    "EnvConfig",
    "FairnessConfig",
    "HUMAN_CENTRIC_V1",
    "InvalidActionError",
    "InvalidActionPolicy",
    "Observation",
    "ObservationSchema",
    "PROFILES",
    "RewardSignals",
    "STANDARD_V1",
    "StepMetadata",
    "StepResult",
    "TrafficSignalEnv",
    "build_observation",
    "get_schema",
]
