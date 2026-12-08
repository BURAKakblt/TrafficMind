"""Test-only controller plugin used by tests/test_b11_delivery.py.

It registers ``standard_dqn`` the same way Sude's registration module will
(docs/ai_integration.md, docs/handoff.md), but with a *scripted* policy
instead of a trained network, so the integration path can be tested
without PyTorch: registry -> backend catalog -> start -> experiments.

This is not a model and is never imported by the application itself.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from simulation.controllers.learned import LearnedControllerConfig, LearnedPolicyController, ModelCard
from simulation.controllers.registry import ControllerSpec, register_controller
from simulation.environment import ACTION_SPACE_ID, STANDARD_V1

SCRIPT = (2, 2, 0, 1, 1, 0)


class ScriptedPolicy:
    """Cycles through SCRIPT; stands in for a trained PolicyModel."""

    def __init__(self) -> None:
        self.calls = 0

    def predict(self, observation: Sequence[float]) -> int:
        assert len(observation) == STANDARD_V1.size
        action = SCRIPT[self.calls % len(SCRIPT)]
        self.calls += 1
        return action


class StubStandardDQN(LearnedPolicyController):
    controller_id = "standard_dqn"
    expected_profile = "standard_v1"


@dataclass(frozen=True)
class StubConfig(LearnedControllerConfig):
    # A default model directory, as the real registration should provide,
    # so the controller can start without extra parameters.
    model_dir: str = "models/standard_dqn/stub"


def _factory(config: StubConfig) -> StubStandardDQN:
    card = ModelCard(
        controller_id="standard_dqn", algorithm="scripted-test", observation_profile="standard_v1",
        observation_schema_id=STANDARD_V1.schema_id, action_space_id=ACTION_SPACE_ID,
        model_file="-", framework="none",
    )
    return StubStandardDQN(ScriptedPolicy(), card, config.decision_interval_s)


SPEC = ControllerSpec("standard_dqn", "Standard DQN", "Test: betikli politika (model değil).", StubConfig, _factory)
register_controller(SPEC, replace=True)
