"""B03 demo: observe the intersection over TraCI and request a safe phase change."""

from __future__ import annotations

import argparse
import json
from typing import Sequence

from simulation.adapters import SimulationSettings, SumoSimulation


def run_demo(duration: float, seed: int, request_phase: str, request_at: float) -> dict:
    timeline: list[dict] = []
    request_result = None
    with SumoSimulation(SimulationSettings(seed=seed)) as sim:
        snapshot = sim.start()
        last_state = None
        while snapshot.time_s < duration:
            if request_result is None and snapshot.time_s >= request_at:
                target = int(request_phase) if request_phase.isdigit() else request_phase
                request_result = sim.request_phase(target).to_dict()
            snapshot = sim.step()
            signal = snapshot.intersection.signal
            if signal.state != last_state:
                last_state = signal.state
                timeline.append(
                    {"time_s": snapshot.time_s, "mode": signal.mode, "kind": signal.kind,
                     "phase": signal.phase_name, "state": signal.state}
                )
        final = snapshot.to_dict()

    final["vehicles"] = final["vehicles"][:3]  # keep the console output short
    return {"request": request_result, "signal_timeline": timeline, "final_snapshot": final}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=60.0)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--request-phase", default="east-west-green", help="green phase name or index")
    parser.add_argument("--request-at", type=float, default=15.0, help="simulation time of the request")
    args = parser.parse_args(argv)
    result = run_demo(args.duration, args.seed, args.request_phase, args.request_at)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
