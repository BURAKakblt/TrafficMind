"""Opt-in registry for frozen V2 research controllers.

Set TRAFFICMIND_CONTROLLER_MODULES=simulation.controllers.v2_registration.
"""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path

from simulation.controllers.registry import ControllerSpec, ControllerUnavailableError, register_controller

ROOT = Path(__file__).resolve().parents[2]
PANEL = ROOT / "experiments" / "published" / "v2-final-v1"


@dataclass(frozen=True)
class FrozenV2Config:
    """Published research controllers take no runtime parameter overrides."""


def _register(verification: dict):
    for identity in verification["controllers"]:
        if not identity.startswith("v2_"):
            continue

        def factory(config, identity=identity):
            from experiments.v2_study import make_controller

            try:
                expected = verification["controllers"][identity]
                if identity.startswith("v2_learned_"):
                    from reinforcement_learning.agents.v2_inference import load_research_controller

                    controller = load_research_controller(identity, expected_sha256=expected["model_sha256"])
                else:
                    controller = make_controller(identity)
                current = sha256(json.dumps(controller.parameters(), sort_keys=True, ensure_ascii=False).encode()).hexdigest()
                if current != expected["config_sha256"]:
                    raise ValueError("Kontrolcü ayarı deney arşiviyle eşleşmiyor.")
                card = getattr(controller, "card", None)
                if (None if card is None else card.training.get("model_sha256")) != expected["model_sha256"]:
                    raise ValueError("Model SHA-256 özeti araştırma arşiviyle eşleşmiyor.")
                return controller
            except Exception as exc:
                raise ControllerUnavailableError(f"{identity}: {exc}") from exc

        learned = identity == verification["candidate"]
        qualified = verification["candidate_qualified"]
        name = ("TrafficMind V2" if qualified else "V2 araştırma adayı") if learned else "V2 yaklaşım baskısı"
        description = ("Nihai panelde değerlendirilen CPU RL denetleyicisi." if learned
                       else "Yaklaşım kuyruklarına dayalı, öğrenmeyen araştırma referansı.")

        def probe(factory=factory):
            controller = factory(FrozenV2Config())
            policy = getattr(controller, "policy", controller)
            details = policy.public_model_details()
            if policy is not controller:
                details["weights_version"] = details["version"]
                details["version"] = controller.model_version
            return details

        register_controller(ControllerSpec(identity, name, description, FrozenV2Config, factory,
                                           probe_model=probe if learned else None))


if (PANEL / "verification.json").is_file():
    _register(json.loads((PANEL / "verification.json").read_text(encoding="utf-8")))
