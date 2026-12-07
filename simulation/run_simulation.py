"""Command-line runner for the B02 four-way SUMO intersection."""

from __future__ import annotations

import argparse
import contextlib
import importlib.abc
import io
import json
import os
import platform
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Sequence

from simulation.config import PassengerAssumptions


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG = PROJECT_ROOT / "simulation" / "scenarios" / "basic_intersection.sumocfg"


@dataclass(frozen=True)
class SimulationResult:
    """Small, serialisable summary returned by :func:`run_simulation`."""

    duration_seconds: float
    seed: int
    gui: bool
    steps: int
    departed_vehicles: int
    arrived_vehicles: int
    final_active_vehicles: int
    passenger_assumptions: dict[str, int]
    total_waiting_person_seconds: float


def _sumo_binary(gui: bool) -> str:
    """Resolve the SUMO binary from the active eclipse-sumo installation."""

    binary_name = "sumo-gui" if gui else "sumo"
    python_version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidates: list[Path] = []
    if os.environ.get("SUMO_HOME"):
        candidates.append(Path(os.environ["SUMO_HOME"]) / "bin" / binary_name)
    candidates.extend(
        [
            Path(sys.prefix) / "lib" / python_version / "site-packages" / "sumo" / "bin" / binary_name,
            Path(sys.prefix).parent / "lib" / python_version / "site-packages" / "sumo" / "bin" / binary_name,
        ]
    )
    if platform.system() == "Darwin":
        # Homebrew's package is a safe fallback when a Desktop/iCloud-backed
        # virtualenv has placeholder (dataless) shared libraries.
        candidates.extend(
            Path("/opt/homebrew").glob(
                f"lib/python*/site-packages/sumo/bin/{binary_name}"
            )
        )
    for candidate in candidates:
        if candidate.is_file() and not _is_cloud_tracked(candidate):
            return str(candidate)

    raise FileNotFoundError(
        f"SUMO binary not found for eclipse-sumo ({binary_name}); checked {candidates}"
    )


def _is_cloud_tracked(binary: Path) -> bool:
    """Detect macOS cloud placeholders that make dyld wait indefinitely."""

    try:
        stat = binary.stat()
        # UF_TRACKED is set on files managed by the macOS cloud file provider.
        # Those SUMO wheels can have shared libraries that are not hydrated.
        return bool(getattr(stat, "st_flags", 0) & 0x8000)
    except OSError:
        return False


class _BlockNumpy(importlib.abc.MetaPathFinder):
    """Keep SUMO's optional NumPy import from hydrating a cloud placeholder."""

    def find_spec(self, fullname: str, path: object = None, target: object = None):
        if fullname == "numpy" or fullname.startswith("numpy."):
            raise ModuleNotFoundError("NumPy is optional for the TraCI adapter")
        return None


def _import_traci():
    """Import TraCI without making the optional NumPy dependency mandatory."""

    sumo_home = os.environ.get("SUMO_HOME")
    if sumo_home:
        tools_path = str(Path(sumo_home) / "tools")
        if tools_path not in sys.path:
            # Prefer the tools shipped with the selected SUMO binary.  This
            # also avoids mixing a cloud-backed site-packages copy with a
            # hydrated Homebrew fallback on macOS.
            sys.path.insert(0, tools_path)

    blocker = _BlockNumpy()
    sys.meta_path.insert(0, blocker)
    try:
        import traci
    finally:
        sys.meta_path.remove(blocker)
    return traci


def run_simulation(
    *,
    duration: float = 300.0,
    seed: int = 42,
    gui: bool = False,
    config_path: Path = DEFAULT_CONFIG,
    passengers: PassengerAssumptions | None = None,
) -> SimulationResult:
    """Run SUMO and collect human-centred waiting-time metrics.

    The simulation is deliberately kept in this adapter layer.  B02 only
    defines the traffic scenario; controllers and RL agents are left for later
    project stages.
    """

    if duration <= 0:
        raise ValueError("duration must be greater than zero")

    config_path = Path(config_path).expanduser().resolve()
    if not config_path.is_file():
        raise FileNotFoundError(f"SUMO configuration does not exist: {config_path}")

    assumptions = passengers or PassengerAssumptions()
    binary = _sumo_binary(gui)
    # eclipse-sumo also uses SUMO_HOME for its tools and auxiliary assets.
    package_root = Path(binary).resolve().parent.parent
    os.environ["SUMO_HOME"] = str(package_root)
    # Importing traci is intentionally delayed: its optional NumPy dependency
    # is not needed for --help, XML checks, or configuration inspection.
    traci = _import_traci()

    command = [
        binary,
        "-c",
        str(config_path),
        "--seed",
        str(seed),
        "--begin",
        "0",
        "--end",
        str(duration),
        "--quit-on-end",
        "--no-step-log",
        "--duration-log.disable",
    ]
    if gui:
        command.extend(["--start", "true"])

    departed = 0
    arrived = 0
    steps = 0
    waiting_person_seconds = 0.0
    label = f"trafficmind-b02-{os.getpid()}"

    # TraCI may need one retry while the SUMO process opens its port; keep the
    # command's stdout machine-readable by hiding that transient notice.
    with contextlib.redirect_stdout(io.StringIO()):
        traci.start(command, label=label)
    try:
        step_length = float(traci.simulation.getDeltaT()) / 1000.0
        while traci.simulation.getTime() < duration:
            traci.simulationStep()
            steps += 1
            departed += len(traci.simulation.getDepartedIDList())
            arrived += len(traci.simulation.getArrivedIDList())

            # A vehicle is waiting below SUMO's 0.1 m/s threshold.  Counting
            # each simulation interval avoids integrating the cumulative
            # getWaitingTime value more than once.
            for vehicle_id in traci.vehicle.getIDList():
                vehicle_type = traci.vehicle.getTypeID(vehicle_id)
                occupancy = assumptions.for_vehicle_type(vehicle_type)
                if traci.vehicle.getSpeed(vehicle_id) < 0.1:
                    waiting_person_seconds += occupancy * step_length

        active = len(traci.vehicle.getIDList())
    finally:
        traci.close()

    return SimulationResult(
        duration_seconds=float(duration),
        seed=seed,
        gui=gui,
        steps=steps,
        departed_vehicles=departed,
        arrived_vehicles=arrived,
        final_active_vehicles=active,
        passenger_assumptions=assumptions.as_dict(),
        total_waiting_person_seconds=round(waiting_person_seconds, 3),
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--duration", type=float, default=300.0, help="simulation duration in seconds")
    parser.add_argument("--seed", type=int, default=42, help="deterministic SUMO random seed")
    parser.add_argument("--gui", action="store_true", help="use sumo-gui instead of headless sumo")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="SUMO .sumocfg path")
    parser.add_argument("--car-passengers", type=int, default=1)
    parser.add_argument("--bus-passengers", type=int, default=40)
    parser.add_argument("--ambulance-passengers", type=int, default=2)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    result = run_simulation(
        duration=args.duration,
        seed=args.seed,
        gui=args.gui,
        config_path=args.config,
        passengers=PassengerAssumptions(
            car=args.car_passengers,
            bus=args.bus_passengers,
            ambulance=args.ambulance_passengers,
        ),
    )
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
