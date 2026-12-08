"""Command-line runner for the four-way SUMO intersection (B02 base, B04 scenarios)."""

from __future__ import annotations

import argparse
import contextlib
import importlib.abc
import importlib.util
import io
import json
import os
import platform
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, Sequence

from simulation.config import PassengerAssumptions
from simulation.metrics.definitions import is_halting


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
    scenario: dict[str, Any] | None = None
    # Set only when a B05 controller drives the signals.
    controller: dict[str, Any] | None = None
    metrics: dict[str, Any] | None = None


def sumo_executable_name(name: str) -> str:
    """SUMO tool file name on this platform ("sumo" -> "sumo.exe" on Windows)."""

    return f"{name}.exe" if platform.system() == "Windows" else name


def _eclipse_sumo_dir() -> Path | None:
    """Directory of the installed ``sumo`` package, found without importing it."""

    spec = importlib.util.find_spec("sumo")
    if spec is None or not spec.submodule_search_locations:
        return None
    return Path(next(iter(spec.submodule_search_locations)))


def _sumo_binary(gui: bool) -> str:
    """Resolve the SUMO binary from the active eclipse-sumo installation."""

    binary_name = sumo_executable_name("sumo-gui" if gui else "sumo")
    python_version = f"python{sys.version_info.major}.{sys.version_info.minor}"
    candidates: list[Path] = []
    if os.environ.get("SUMO_HOME"):
        candidates.append(Path(os.environ["SUMO_HOME"]) / "bin" / binary_name)
    # The installed eclipse-sumo package, wherever the platform puts it
    # (Windows venvs use Lib\site-packages and .exe binaries).
    package_dir = _eclipse_sumo_dir()
    if package_dir is not None:
        candidates.append(package_dir / "bin" / binary_name)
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
        # TraCI >= 1.0 reports the step length in seconds.
        step_length = float(traci.simulation.getDeltaT())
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
                if is_halting(traci.vehicle.getSpeed(vehicle_id)):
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


def _arrival_rate(text: str) -> tuple[str, float]:
    approach, sep, value = text.partition("=")
    if not sep:
        raise argparse.ArgumentTypeError(f"expected APPROACH=VEHICLES_PER_HOUR, got {text!r}")
    return approach.strip(), float(value)


def _turn_ratios(text: str):
    from simulation.scenarios import TurnRatios

    try:
        right, straight, left = (float(part) for part in text.split(","))
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected RIGHT,STRAIGHT,LEFT, got {text!r}") from None
    return TurnRatios(right, straight, left)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", help="registered scenario id (see --list-scenarios)")
    parser.add_argument("--list-scenarios", action="store_true", help="print the registered scenarios and exit")
    parser.add_argument("--duration", type=float, help="simulation duration in seconds (default: 300 or the scenario's)")
    parser.add_argument("--seed", type=int, help="deterministic random seed (default: 42 or the scenario's)")
    parser.add_argument("--gui", action="store_true", help="use sumo-gui instead of headless sumo")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG, help="SUMO .sumocfg path (without --scenario)")
    parser.add_argument("--car-passengers", type=int)
    parser.add_argument("--bus-passengers", type=int)
    parser.add_argument("--ambulance-passengers", type=int)

    group = parser.add_argument_group("scenario overrides")
    group.add_argument("--density", type=float, help="multiplier for every approach's arrival rate")
    group.add_argument("--bus-share", type=float, help="bus share of generated vehicles, 0..1")
    group.add_argument("--turn-ratios", type=_turn_ratios, help="RIGHT,STRAIGHT,LEFT shares, e.g. 0.2,0.6,0.2")
    group.add_argument("--arrival-rate", type=_arrival_rate, action="append", default=[],
                       metavar="APPROACH=VPH", help="vehicles per hour for one approach; repeatable")
    group.add_argument("--ambulance-approach", choices=("north", "south", "east", "west"))
    group.add_argument("--ambulance-time", type=float, help="ambulance entry time in seconds")
    group.add_argument("--ambulance-turn", choices=("right", "straight", "left"))

    control = parser.add_argument_group("signal control (B05)")
    control.add_argument("--controller", metavar="ID",
                         help="control algorithm id (see --list-controllers); omitted, SUMO's static program runs (B02)")
    control.add_argument("--controller-param", type=_controller_param, action="append", default=[],
                         metavar="KEY=VALUE", help="controller parameter, e.g. green_s=30,25 or max_green_s=50")
    control.add_argument("--list-controllers", action="store_true", help="print the controllers and exit")

    emergency = parser.add_argument_group("ambulance priority (B06, requires --controller)")
    emergency.add_argument("--ambulance-priority", action="store_true", help="enable the ambulance priority layer")
    emergency.add_argument("--priority-detection-distance", type=float, metavar="M",
                           help="request priority within this distance to the stop line (default 150)")
    emergency.add_argument("--priority-max-time", type=float, metavar="S",
                           help="maximum priority duration per ambulance (default 120)")
    emergency.add_argument("--priority-policy", choices=("nearest", "first_detected"),
                           help="order for several ambulances (default nearest)")
    emergency.add_argument("--priority-clearance-distance", type=float, metavar="M",
                           help="distance along the exit edge that completes the crossing (default 10)")
    return parser


def _passengers(args: argparse.Namespace, base: PassengerAssumptions) -> PassengerAssumptions:
    return PassengerAssumptions(
        car=base.car if args.car_passengers is None else args.car_passengers,
        bus=base.bus if args.bus_passengers is None else args.bus_passengers,
        ambulance=base.ambulance if args.ambulance_passengers is None else args.ambulance_passengers,
    )


def _resolve_scenario(args: argparse.Namespace):
    from simulation.scenarios import AmbulanceEvent, get_scenario

    scenario = get_scenario(args.scenario)
    ambulances = None
    if any(v is not None for v in (args.ambulance_approach, args.ambulance_time, args.ambulance_turn)):
        base = scenario.ambulances[0] if scenario.ambulances else AmbulanceEvent("west", 0.0)
        if not scenario.ambulances and args.ambulance_time is None:
            raise ValueError("--ambulance-time is required for scenarios without a default ambulance")
        ambulances = (
            AmbulanceEvent(
                approach=args.ambulance_approach or base.approach,
                time_s=base.time_s if args.ambulance_time is None else args.ambulance_time,
                turn=args.ambulance_turn or base.turn,
            ),
        )
    return scenario.with_overrides(
        duration_s=args.duration,
        seed=args.seed,
        density=args.density,
        passengers=_passengers(args, scenario.passengers),
        bus_share=args.bus_share,
        turns=args.turn_ratios,
        arrival_rates=dict(args.arrival_rate) or None,
        ambulances=ambulances,
    )


def _controller_param(text: str) -> tuple[str, str]:
    key, sep, value = text.partition("=")
    if not sep:
        raise argparse.ArgumentTypeError(f"expected KEY=VALUE, got {text!r}")
    return key.strip(), value.strip()


def _emergency_config(args: argparse.Namespace):
    from simulation.controllers.emergency import EmergencyPriorityConfig

    options = {
        "detection_distance_m": args.priority_detection_distance,
        "max_priority_s": args.priority_max_time,
        "policy": args.priority_policy,
        "clearance_distance_m": args.priority_clearance_distance,
    }
    if not args.ambulance_priority:
        return None
    return EmergencyPriorityConfig(**{key: value for key, value in options.items() if value is not None})


def _run_with_controller(args: argparse.Namespace, duration: float, seed: int, config_path: Path,
                         passengers: PassengerAssumptions, planned: int | None) -> SimulationResult:
    from simulation.adapters import SimulationSettings
    from simulation.controllers.registry import create_controller
    from simulation.controllers.runner import run_controlled

    controller = create_controller(args.controller, dict(args.controller_param))
    settings = SimulationSettings(
        config_path=config_path, seed=seed, gui=args.gui, end_time_s=duration, passengers=passengers
    )
    metrics = run_controlled(settings, duration, controller, planned_vehicles=planned, emergency=_emergency_config(args))
    return SimulationResult(
        duration_seconds=float(duration),
        seed=seed,
        gui=args.gui,
        steps=metrics.steps,
        departed_vehicles=metrics.departed_vehicles,
        arrived_vehicles=metrics.arrived_vehicles,
        final_active_vehicles=metrics.active_vehicles,
        passenger_assumptions=passengers.as_dict(),
        total_waiting_person_seconds=metrics.total_waiting_person_seconds,
        controller={"id": metrics.controller, "parameters": metrics.controller_parameters},
        metrics=metrics.to_dict(),
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.list_scenarios:
        from simulation.scenarios import DEFAULT_REGISTRY

        for scenario in DEFAULT_REGISTRY.all():
            print(f"{scenario.scenario_id:24} {scenario.description}")
        return 0
    if args.list_controllers:
        from simulation.controllers.registry import CONTROLLERS

        for spec in CONTROLLERS.values():
            status = "available" if spec.available else f"unavailable: {spec.unavailable_reason}"
            print(f"{spec.controller_id:18} {spec.display_name:18} {spec.description} [{status}]")
        return 0
    if args.controller_param and args.controller is None:
        parser.error("--controller-param requires --controller")
    priority_options = [args.priority_detection_distance, args.priority_max_time,
                        args.priority_policy, args.priority_clearance_distance]
    if args.ambulance_priority and args.controller is None:
        parser.error("--ambulance-priority requires --controller")
    if any(v is not None for v in priority_options) and not args.ambulance_priority:
        parser.error("priority options require --ambulance-priority")

    overrides = [args.density, args.bus_share, args.turn_ratios, args.arrival_rate,
                 args.ambulance_approach, args.ambulance_time, args.ambulance_turn]
    scenario_info = None
    planned = None
    if args.scenario is None:
        if any(value not in (None, []) for value in overrides):
            parser.error("scenario overrides require --scenario")
        duration = 300.0 if args.duration is None else args.duration
        seed = 42 if args.seed is None else args.seed
        config_path = args.config
        passengers = _passengers(args, PassengerAssumptions())
    else:
        from simulation.scenarios import ScenarioNotFoundError, materialize

        try:
            scenario = _resolve_scenario(args)
        except (ScenarioNotFoundError, ValueError) as exc:
            parser.error(str(exc.args[0] if isinstance(exc, KeyError) else exc))
        files = materialize(scenario)
        duration, seed, config_path, passengers = scenario.duration_s, scenario.seed, files.config_path, scenario.passengers
        planned = sum(files.vehicles_by_type.values())
        scenario_info = {**files.to_dict(), "parameters": scenario.to_dict()}

    if args.controller is None:
        result = run_simulation(
            duration=duration, seed=seed, gui=args.gui, config_path=config_path, passengers=passengers
        )
    else:
        try:
            result = _run_with_controller(args, duration, seed, config_path, passengers, planned)
        except (KeyError, ValueError, RuntimeError) as exc:
            # Unknown, unavailable (e.g. DQN not integrated yet) or invalid parameters.
            parser.error(str(exc.args[0] if isinstance(exc, KeyError) else exc))
    if scenario_info is not None:
        result = replace(result, scenario=scenario_info)
    print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
