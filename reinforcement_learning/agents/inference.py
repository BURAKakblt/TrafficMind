"""CPU inference for the two reviewed release bundles."""

from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from simulation.controllers.learned import (
    MODELS_ROOT, PROJECT_ROOT, LearnedPolicyController, ModelCard,
    ModelCompatibilityError, ModelLoaderUnavailableError, ModelNotFoundError,
)
from simulation.environment.fairness import FairnessConfig

RELEASE = "final-20261210-v1"
PACKAGES = {
    "standard_dqn": ("standard_v1", "b81f61beb09ea2a2e6b5ae06bc3d65f483d4fd951a400b7e8166545ae684772d"),
    "human_centric_dqn": ("human_centric_v1", "9294569e8759ac4628d9da1d0c51991439c847b9619e854b9ba50fb5cf5af54d"),
}


class CpuPolicy:
    def __init__(self, model, numpy):
        self.model = model
        self.numpy = numpy

    def predict(self, observation) -> int:
        array = self.numpy.asarray(observation, dtype=self.numpy.float32)
        action, _ = self.model.predict(array, deterministic=True)
        return int(action.item())


@lru_cache(maxsize=len(PACKAGES))
def _policy(archive: bytes, profile_size: int) -> CpuPolicy:
    try:
        import numpy
        from gymnasium.spaces import Box, Discrete
        from stable_baselines3 import DQN
    except Exception as exc:
        raise ModelLoaderUnavailableError("RL bağımlılıkları yüklenemedi. requirements-rl.txt dosyasını kontrol edin.") from exc
    try:
        model = DQN.load(BytesIO(archive), device="cpu", print_system_info=False)
        observation, action = model.observation_space, model.action_space
        if (not isinstance(observation, Box) or observation.shape != (profile_size,)
                or observation.dtype != numpy.float32 or not (observation.low == 0).all()
                or not (observation.high == 1).all() or not isinstance(action, Discrete)
                or action.n != 3 or action.start != 0 or model.device.type != "cpu"):
            raise ValueError("Gözlem, aksiyon veya cihaz sözleşmesi uyuşmuyor.")
        if list(model.policy.net_arch) != [64, 64]:
            raise ValueError("Ağ mimarisi model kartıyla uyuşmuyor.")
        return CpuPolicy(model, numpy)
    except Exception as exc:
        raise ModelLoaderUnavailableError(f"CPU DQN paketi yüklenemedi: {exc}") from exc


def _directory(controller_id: str, requested: str) -> Path:
    try:
        # Canonicalize platform aliases in the parent (such as macOS /var).
        # Keep the model root and bundle path lexical so symlinks fail validation.
        expected = MODELS_ROOT.parent.resolve() / MODELS_ROOT.name / controller_id / "final" / RELEASE
        path = Path(requested) if requested else expected
        if (PROJECT_ROOT / path).resolve() != expected or expected.resolve() != expected:
            raise ValueError("Yalnız ilgili controller’ın onaylı nihai model dizini kullanılabilir.")
    except (OSError, RuntimeError) as exc:
        raise ValueError("Model dizini çözümlenemedi.") from exc
    return expected


def _validated_card(directory: Path, controller_id: str, interval: float | None) -> ModelCard:
    profile, digest = PACKAGES[controller_id]
    if interval is not None and interval != 5:
        raise ValueError("Nihai DQN karar aralığı 5 saniyedir.")
    try:
        if (directory / "model_card.json").resolve() != directory / "model_card.json":
            raise ValueError("Model kartı bağlantı üzerinden yüklenemez.")
        card = ModelCard.load(directory)
        schema = card.validate(profile, 5)
        info = card.training
        hyper = info["hyperparameters"]
        human = controller_id == "human_centric_dqn"
        reward = {"scale": 500.0 if human else 100.0, "observation_profile": profile}
        if human:
            reward.update(fairness_weight=1.0, vehicle_weight=0.0)
        if (card.controller_id != controller_id or card.framework != "stable-baselines3"
                or card.algorithm != "DQN" or card.model_file != "model.zip"
                or info["model_sha256"] != digest or info["observation_size"] != schema.size
                or info["action_size"] != 3 or info["device"] != "cpu"
                or info["policy"] != "MlpPolicy" or info["purpose"] != "final"
                or info["reward"] != reward or info["fairness"] != {"enabled": human, "max_unserved_s": 90}
                or type(info["fairness"]["enabled"]) is not bool or hyper["waiting_threshold_s"] != 90
                or hyper["decision_interval_s"] != 5 or hyper["net_arch"] != [64, 64]
                or hyper["total_steps"] != 100_000 or info["steps"] != 30_000
                or info["training_seed"] != (42 if human else 21)
                or hyper["training_seed"] != info["training_seed"]):
            raise ModelCompatibilityError("Model kartı onaylı DQN paketinin eğitim sözleşmesiyle uyuşmuyor.")
    except (ValueError, KeyError, TypeError, AttributeError, RuntimeError) as exc:
        raise ModelLoaderUnavailableError(f"Model kartı geçersiz: {exc}") from exc
    return card


def create_release_controller(controller_id: str, model_dir: str = "",
                              decision_interval_s: float | None = None) -> LearnedPolicyController:
    directory = _directory(controller_id, model_dir)
    card = _validated_card(directory, controller_id, decision_interval_s)
    file = directory / "model.zip"
    try:
        if file.resolve() != file:
            raise ModelLoaderUnavailableError("Model ZIP bağlantı üzerinden yüklenemez.")
        with file.open("rb") as stream:
            archive = stream.read(512 * 1024 + 1)
    except FileNotFoundError as exc:
        raise ModelNotFoundError("Nihai model.zip bulunamadı.") from exc
    digest = sha256(archive).hexdigest()
    if digest != PACKAGES[controller_id][1]:
        raise ModelLoaderUnavailableError("Model ZIP SHA-256 özeti onaylı ağırlıklarla eşleşmiyor.")
    model = _policy(archive, card.training["observation_size"])
    controller = LearnedPolicyController(model, card, fairness=FairnessConfig(**card.training["fairness"]))
    controller.controller_id = controller_id
    controller.model_version = RELEASE
    return controller
