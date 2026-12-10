"""Measure v1 clipping, Q scores, and effective phase actions from the saved pilots."""

import argparse
from collections import Counter
from pathlib import Path
from statistics import fmean

import numpy as np
import torch
from stable_baselines3 import DQN

from reinforcement_learning.training.config import MODEL_PROFILES, TrainingConfig
from reinforcement_learning.training.environment import make_episode
from reinforcement_learning.training.records import read_json, write_json
from simulation.controllers.learned import MODELS_ROOT, PROJECT_ROOT
from simulation.environment import Action, ActionSpace, get_schema


def audit_pilots(base: Path, output: Path) -> None:
    routes = output.parent / "optimization-pilot-routes"
    reports = {}
    actions = ActionSpace()
    config = TrainingConfig()
    torch.set_num_threads(1)
    for controller, profile in MODEL_PROFILES.items():
        run = base / controller / "pilot/s07-cpu"
        model = DQN.load(run / "best/model.zip", device="cpu")
        model.load_replay_buffer(run / "checkpoints/step-000005000/replay.pkl")
        steps = read_json(run / "steps.json")
        buffer = model.replay_buffer
        np.testing.assert_array_equal(buffer.actions[:5000, 0, 0], [step["requested_action"] for step in steps])
        schema = get_schema(profile)
        validations = []
        for scenario, seed in config.validation_cases():
            with make_episode(controller, config, scenario, routes) as gym_env:
                observation, metadata = gym_env.reset(options={"traffic_seed": seed})
                audit = Counter()
                q_values, normalized, raw = [], [], []
                costs = Counter()
                while True:
                    simulation = gym_env._environment
                    values = simulation.get_observation().values
                    signal = simulation._snapshot.intersection.signal
                    with torch.inference_mode():
                        q = model.q_net(torch.as_tensor(observation).unsqueeze(0))[0].numpy()
                    action = int(q.argmax())
                    q_values.append(q)
                    normalized.append(observation)
                    raw.append(values)
                    audit[f"action_{action}"] += 1
                    first = actions.to_decision(Action(action), signal)
                    hold = actions.to_decision(Action.KEEP, signal)
                    if first.phase == hold.phase:
                        audit["same_phase_request_as_keep"] += 1
                    observation, reward, terminated, truncated, info = gym_env.step(action)
                    audit["actual_green_switches"] += info["reward_signals"]["green_switches"]
                    audit["priority_at_decision"] += info["emergency_override_at_decision"]
                    audit["fairness_events"] += info["fairness_intervention"] is not None
                    audit["applied_action_differs"] += info["applied_action"] != action
                    audit["blocked_decisions"] += info["reward_signals"]["blocked_vehicles_now"] > 0
                    for key, value in info["reward_components"].items():
                        if key.endswith("cost") or key == "fairness_penalty":
                            costs[key] += value
                    if terminated or truncated:
                        break
                values, scaled, q_data = map(np.asarray, (raw, normalized, q_values))
                ordered = np.sort(q_data, axis=1)
                validations.append({
                    "scenario": scenario, "seed": seed, "fingerprint": metadata["demand_fingerprint"],
                    "decisions": len(q_data), "metrics": gym_env.get_metrics().to_dict(),
                    "behavior": dict(audit), "reward_components": dict(costs),
                    "q_min": q_data.min(axis=0).tolist(), "q_max": q_data.max(axis=0).tolist(),
                    "q_mean": q_data.mean(axis=0).tolist(),
                    "greedy_gap_mean": float(np.mean(ordered[:, -1] - ordered[:, -2])),
                    "features": {
                        feature.name: {"raw_max": float(values[:, i].max()), "at_zero": int((scaled[:, i] == 0).sum()),
                                       "at_one": int((scaled[:, i] == 1).sum()),
                                       "strictly_clipped": int((values[:, i] > feature.scale).sum())}
                        for i, feature in enumerate(schema.features)
                    },
                })
        training_costs = {
            key: fmean(step["cost"][key] for step in steps)
            for key in ("network_waiting_cost", "blocked_waiting_cost", "fairness_penalty", "reward")
        }
        reports[controller] = {
            "cases": validations, "training_cost_means_per_step": training_costs,
            "training_proposed_counts": dict(Counter(step["requested_action"] for step in steps)),
            "training_applied_counts": dict(Counter(step["applied_action"] for step in steps)),
            "training_behavior": {key: sum(condition(step) for step in steps) for key, condition in {
                "fairness": lambda step: step["fairness_intervention"] is not None,
                "ambulance": lambda step: step["emergency_override_at_decision"],
                "different_actions": lambda step: step["requested_action"] != step["applied_action"],
                "exploration_floor": lambda step: step["effective_epsilon"] <= 0.050001,
            }.items()},
        }
        print(controller, [row["behavior"] for row in validations], training_costs, flush=True)
    output.parent.mkdir(parents=True, exist_ok=True)
    write_json(output, reports)

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, default=MODELS_ROOT)
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / ".local-tools/optimization_pilot_audit.json")
    args = parser.parse_args()
    audit_pilots(args.models, args.output)


if __name__ == "__main__":
    main()
