"""Versioned multi-objective waiting cost for V2 research."""
from dataclasses import dataclass

from reinforcement_learning.rewards.waiting import HumanCentricReward
from simulation.environment.signals import RewardSignals


@dataclass(frozen=True)
class V2Reward:
    mode: str = "mixed"
    observation_profile: str = "trafficmind_v3"

    def __post_init__(self):
        if self.mode not in {"person", "mixed", "dynamic", "tail", "constrained"}:
            raise ValueError("unknown V2 reward mode")

    def __call__(self, signals: RewardSignals):
        if self.mode == "dynamic":
            queues = signals.queue_vehicles_by_approach
            opposite = queues.get("north", 0) + queues.get("south", 0)
            total = sum(queues.values())
            imbalance = abs(2 * opposite - total) / max(total, 1)
            vehicle_weight, fairness_weight = 1 + 2 * imbalance, 2
        else:
            vehicle_weight, fairness_weight = {
                "person": (0, 1), "mixed": (2, 1), "tail": (2, 5), "constrained": (3, 8),
            }[self.mode]
        return HumanCentricReward(observation_profile=self.observation_profile,
                                  vehicle_weight=vehicle_weight, fairness_weight=fairness_weight)(signals)
