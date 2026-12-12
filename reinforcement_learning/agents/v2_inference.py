"""Hash-checked CPU inference for independently named V2 research packages."""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re

import numpy as np
from stable_baselines3 import DQN, PPO

from simulation.controllers.learned import LearnedPolicyController, ModelCard, ModelCompatibilityError
from simulation.environment import FairnessConfig

LOCAL = Path(".local-tools/trafficmind-v2/models")
PUBLISHED = Path(__file__).resolve().parents[2] / "models" / "trafficmind_v2"


class CpuResearchPolicy:
    def __init__(self, loaded):
        self.model = loaded

    def predict(self, observation):
        action, _ = self.model.predict(np.asarray(observation, dtype=np.float32), deterministic=True)
        return int(action.item())


@lru_cache(maxsize=16)
def _load_policy(algorithm: str, payload: bytes):
    model = (PPO if algorithm == "ppo" else DQN).load(BytesIO(payload), device="cpu")
    return CpuResearchPolicy(model)


def load_research_controller(controller_id: str, root: Path | None = None, *, expected_sha256: str | None = None):
    if not re.fullmatch(r"v2_learned_[a-z0-9_]+", controller_id):
        raise ModelCompatibilityError("invalid V2 model identity")
    if root is None:
        root = PUBLISHED if (PUBLISHED / controller_id).is_dir() else LOCAL
    directory = root / controller_id
    card = ModelCard.load(directory)
    schema = card.validate()
    if card.controller_id != controller_id or card.model_file != "model.zip" or card.framework != "stable-baselines3":
        raise ModelCompatibilityError("V2 model identity mismatch")
    weights = (directory / card.model_file).read_bytes()
    digest = sha256(weights).hexdigest()
    if digest != card.training.get("model_sha256") or (expected_sha256 is not None and digest != expected_sha256):
        raise ModelCompatibilityError("V2 ZIP SHA-256 mismatch")
    policy = _load_policy(card.algorithm, weights)
    model = policy.model
    if (model.device.type != "cpu" or model.observation_space.shape != (schema.size,)
            or model.observation_space.dtype != np.float32 or not (model.observation_space.low == 0).all()
            or not (model.observation_space.high == 1).all() or model.action_space.n != 3
            or model.action_space.start != 0):
        raise ModelCompatibilityError("V2 model space or CPU mismatch")
    controller = LearnedPolicyController(policy, card, fairness=FairnessConfig(**card.training["fairness"]))
    controller.controller_id = controller_id
    controller.model_version = card.training["version"]
    return controller
