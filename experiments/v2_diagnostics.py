"""V1 policy traces on the separate V2 development seed panel."""
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

import numpy as np

from experiments.final_evaluation import SCENARIOS
from simulation.controllers.base import StepContext
from simulation.controllers.emergency import EmergencyPriorityConfig
from experiments.v2_study import make_controller
from simulation.controllers.runner import ControlledSession
from simulation.environment.observation import build_observation
from simulation.metrics.definitions import is_halting
from simulation.scenarios import build_settings, get_scenario, planned_demand

ROOT = Path(".local-tools/trafficmind-v2")


def diagnose(scenario_id: str, seed: int, controller_id: str) -> dict:
    scenario = get_scenario(scenario_id).with_overrides(duration_s=300, seed=seed)
    controller = make_controller(controller_id)
    settings = build_settings(scenario, ROOT / "routes", connect_retry_interval_s=.025)
    emergency = EmergencyPriorityConfig() if scenario.ambulances else None
    traces, waits = [], {}
    clipping = Counter()
    with ControlledSession(settings, controller, emergency, planned_demand(scenario)) as session:
        snapshot = session.start()
        while snapshot.time_s < scenario.duration_s:
            old = snapshot
            collector = session.collector
            time = old.time_s
            if time % 5:
                snapshot = session.step()
                for vehicle in snapshot.vehicles:
                    waits[vehicle.vehicle_id] = {
                        "wait": collector.waiting_of(vehicle.vehicle_id), "class": vehicle.vehicle_class,
                        "people": vehicle.passengers,
                    }
                continue
            signal = old.intersection.signal
            stopped = [v for v in old.vehicles if v.approach is not None and is_halting(v.speed_mps)]
            waiting = {v.vehicle_id: collector.waiting_of(v.vehicle_id) for v in stopped}
            trace = dict(t=time, phase=signal.phase_name, green_s=signal.elapsed_s, kind=signal.kind,
                         queued={a: row.queue_vehicles for a, row in old.intersection.approaches.items()},
                         max_wait=max(waiting.values(), default=0), over90=sum(w > 90 for w in waiting.values()),
                         pending=len(old.pending_vehicle_ids), crossed=old.intersection.throughput.vehicles_total)
            if hasattr(controller, "schema") and hasattr(controller.model.model, "q_net"):
                context = StepContext(old, collector, settings.timings, session.priority_vehicle)
                vector = build_observation(controller.schema, context)
                clipping.update(f.name for v, f in zip(vector.values, controller.schema.features) if v > f.scale)
                import torch

                with torch.inference_mode():
                    tensor = torch.as_tensor(np.asarray(vector.normalized, dtype=np.float32)[None, :])
                    trace["q_probe"] = controller.model.model.q_net(tensor).tolist()[0]
            snapshot = session.step()
            for vehicle in snapshot.vehicles:
                waits[vehicle.vehicle_id] = {
                    "wait": collector.waiting_of(vehicle.vehicle_id), "class": vehicle.vehicle_class,
                    "people": vehicle.passengers,
                }
            event = session.last_policy_decision
            trace["action"] = event.to_dict() if event is not None and event.time_s == time else None
            traces.append(trace)
        report = session.report().to_dict()
    return {"scenario": scenario_id, "seed": seed, "controller": controller_id,
            "report": report, "steps": traces, "waits": waits, "clipping": dict(clipping),
            "fairness_events": [e.to_dict() for e in session.fairness_interventions],
            "requests": dict(session.statuses), "switches": session.switches}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controllers", nargs="+", default=["density_based", "standard_dqn", "human_centric_dqn"])
    args = parser.parse_args()
    out = ROOT / "diagnostics.jsonl"
    ROOT.mkdir(parents=True, exist_ok=True)
    seen = {(r["scenario"], r["seed"], r["controller"]) for r in
            (json.loads(line) for line in out.read_text().splitlines())} if out.exists() else set()
    with out.open("a", encoding="utf-8") as stream:
        for scenario in SCENARIOS:
            for seed in range(4000, 4004):
                for controller in args.controllers:
                    if (scenario, seed, controller) in seen:
                        continue
                    result = diagnose(scenario, seed, controller)
                    stream.write(json.dumps(result, ensure_ascii=False) + "\n")
                    stream.flush()
                    print(scenario, seed, controller, flush=True)


if __name__ == "__main__":
    main()
