"""Integration contract for trained (e.g. DQN) signal control policies.

Nothing here trains or loads a real model.  It fixes how a model trained
with :class:`simulation.environment.TrafficSignalEnv` is later plugged into
the controller registry, the experiment runner and (later) the API:

* A model lives in its own directory, by convention
  ``models/<controller_id>/<run_name>/``, containing the model file and a
  ``model_card.json`` (:class:`ModelCard`).
* The card records the observation profile and ``schema_id``, the action
  space id and the decision interval.  :meth:`ModelCard.validate` refuses a
  model whose contract differs from the code (``ModelCompatibilityError``).
* A :class:`ModelLoader` turns the file into a :class:`PolicyModel`.  The
  framework-specific loader (PyTorch, ...) is written together with the DQN;
  the default :class:`UnavailableLoader` always raises.
* :class:`LearnedPolicyController` is the inference-only controller: every
  ``decision_interval_s`` it builds the observation with the same builder as
  the environment, asks ``model.predict`` for an action id and turns it into
  a phase request for the safety layer.  Training never happens here.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields, replace
from pathlib import Path
from typing import Any, ClassVar, Protocol, Sequence

from simulation.adapters.models import IntersectionState
from simulation.controllers.base import ControlContext, ControlDecision, StepContext, TrafficController
from simulation.environment.actions import ACTION_SPACE_ID, Action, ActionSpace, InvalidActionError
from simulation.environment.fairness import FairnessConfig, FairnessGuard
from simulation.environment.observation import ObservationSchema, build_observation, get_schema

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MODELS_ROOT = PROJECT_ROOT / "models"
MODEL_CARD_NAME = "model_card.json"


class ModelNotFoundError(FileNotFoundError):
    pass


class ModelCompatibilityError(ValueError):
    pass


class ModelLoaderUnavailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class ModelCard:
    controller_id: str
    algorithm: str
    observation_profile: str
    observation_schema_id: str
    action_space_id: str
    # Model file name, relative to the card's directory.
    model_file: str
    framework: str
    decision_interval_s: float = 5.0
    created_at: str | None = None
    # Free-form training provenance: seeds, scenarios, episodes, git commit...
    training: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def load(cls, model_dir: Path) -> ModelCard:
        path = Path(model_dir) / MODEL_CARD_NAME
        if not path.is_file():
            raise ModelNotFoundError(f"model card not found: {path}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ModelCompatibilityError(f"model card is not valid JSON: {path}: {exc}") from None
        known = {f.name for f in fields(cls)}
        required = {"controller_id", "algorithm", "observation_profile", "observation_schema_id",
                    "action_space_id", "model_file", "framework"}
        missing = required - set(data)
        if missing:
            raise ModelCompatibilityError(f"model card {path} misses fields: {sorted(missing)}")
        return cls(**{k: v for k, v in data.items() if k in known})

    def save(self, model_dir: Path) -> Path:
        path = Path(model_dir) / MODEL_CARD_NAME
        path.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return path

    def validate(self, expected_profile: str | None = None, decision_interval_s: float | None = None) -> ObservationSchema:
        """Check the card against the current code; return its schema."""

        try:
            schema = get_schema(self.observation_profile)
        except ValueError as exc:
            raise ModelCompatibilityError(str(exc)) from None
        problems = []
        if expected_profile is not None and self.observation_profile != expected_profile:
            problems.append(f"profile {self.observation_profile!r} != expected {expected_profile!r}")
        if self.observation_schema_id != schema.schema_id:
            problems.append(f"schema {self.observation_schema_id!r} != current {schema.schema_id!r}")
        if self.action_space_id != ACTION_SPACE_ID:
            problems.append(f"action space {self.action_space_id!r} != current {ACTION_SPACE_ID!r}")
        if decision_interval_s is not None and self.decision_interval_s != decision_interval_s:
            problems.append(f"decision interval {self.decision_interval_s} != requested {decision_interval_s}")
        if problems:
            raise ModelCompatibilityError("incompatible model: " + "; ".join(problems))
        return schema


class PolicyModel(Protocol):
    def predict(self, observation: Sequence[float]) -> int:
        """Greedy (deterministic) action id for one normalized observation."""
        ...


class ModelLoader(Protocol):
    def load(self, card: ModelCard, model_path: Path) -> PolicyModel: ...


class UnavailableLoader:
    """Placeholder until a framework-specific loader exists."""

    def load(self, card: ModelCard, model_path: Path) -> PolicyModel:
        raise ModelLoaderUnavailableError(
            f"no model loader for framework {card.framework!r}; implement a ModelLoader "
            "(see docs/ai_integration.md)"
        )


@dataclass(frozen=True)
class LearnedControllerConfig:
    # Directory with model_card.json and the model file.
    model_dir: str = ""
    # None: use the interval recorded in the model card.
    decision_interval_s: float | None = None


class LearnedPolicyController(TrafficController):
    """Inference-only controller around a :class:`PolicyModel`."""

    controller_id = "learned_policy"
    # Subclasses pin the profile they were trained with (e.g. "standard_v1").
    expected_profile: ClassVar[str | None] = None
    model_version: str | None = None

    def __init__(self, model: PolicyModel, card: ModelCard, decision_interval_s: float | None = None,
                 *, fairness: FairnessConfig | None = None) -> None:
        super().__init__()
        self.schema = card.validate(self.expected_profile, decision_interval_s)
        self.model = model
        self.card = card
        self.decision_interval_s = card.decision_interval_s
        self.action_space = ActionSpace()
        self.fairness = FairnessGuard(fairness or FairnessConfig())
        self.reset()

    @classmethod
    def from_directory(cls, model_dir: Path | str, loader: ModelLoader,
                       decision_interval_s: float | None = None, *,
                       fairness: FairnessConfig | None = None) -> LearnedPolicyController:
        model_dir = Path(model_dir)
        card = ModelCard.load(model_dir)
        card.validate(cls.expected_profile, decision_interval_s)
        model_path = model_dir / card.model_file
        if not model_path.is_file():
            raise ModelNotFoundError(f"model file not found: {model_path}")
        model = loader.load(card, model_path)
        if fairness is None:
            return cls(model, card, decision_interval_s)
        return cls(model, card, decision_interval_s, fairness=fairness)

    def reset(self) -> None:
        self._context: StepContext | None = None
        self._last_decision: float | None = None
        self.fairness.reset()

    def attach(self, context: ControlContext) -> None:
        self.fairness.attach(context)

    def on_step(self, context: StepContext) -> None:
        self._context = context

    def _consume_decision_slot(self, now: float) -> bool:
        if self._last_decision is not None and now - self._last_decision < self.decision_interval_s - 1e-9:
            return False
        self._last_decision = now
        return True

    def observe(self, observation: IntersectionState, now: float) -> None:
        # Ambulance priority skips policy inference, but the training decision
        # interval still elapses. Resume on the same schedule as the environment.
        self.fairness.observe(observation, now)
        self._consume_decision_slot(now)

    def decide(self, observation: IntersectionState, now: float) -> ControlDecision:
        if self._context is None:
            raise RuntimeError(f"{self.controller_id} needs on_step() context before decide()")
        self.fairness.observe(observation, now)
        if not self._consume_decision_slot(now):
            return ControlDecision.keep("between decision points")
        vector = build_observation(self.schema, self._context).normalized
        action = self.model.predict(vector)
        if not self.action_space.is_valid(action):
            raise InvalidActionError(f"model returned invalid action {action!r}")
        return replace(self.fairness.decide(Action(action), observation, now), proposed_action=action)

    def public_model_details(self) -> dict:
        training = self.card.training
        hyper = training.get("hyperparameters", {})
        return {
            "algorithm": self.card.algorithm, "version": self.model_version,
            "observation_profile": self.schema.profile, "observation_size": self.schema.size,
            "action_schema": self.card.action_space_id, "decision_interval_s": self.decision_interval_s,
            "device": training.get("device"), "network": hyper.get("net_arch"),
            "training_seed": training.get("training_seed"), "checkpoint": training.get("steps"),
            "training_budget": hyper.get("total_steps", hyper.get("steps")), "reward": training.get("reward"),
            "fairness": asdict(self.fairness.config),
            "soft_threshold_s": hyper.get("waiting_threshold_s", 90 if (training.get("reward") or {}).get("mode") else None),
        }

    def parameters(self) -> dict[str, Any]:
        # Keep API/run provenance compact. Full validation traces stay in the package.
        training = {key: value for key, value in self.card.training.items()
                    if key not in ("validation", "independent_validation")}
        card = asdict(replace(self.card, training=training))
        return {"model_card": card, "decision_interval_s": self.decision_interval_s,
                "fairness": asdict(self.fairness.config)}
