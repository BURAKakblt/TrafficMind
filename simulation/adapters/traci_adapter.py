"""Lifecycle management for a TraCI-controlled SUMO simulation.

``SumoSimulation`` owns one SUMO process and its TraCI connection.  It uses a
labelled connection, so several simulations (e.g. parallel RL environments)
can run side by side in one Python process.

Typical use::

    with SumoSimulation(SimulationSettings(seed=42)) as sim:
        sim.start()
        sim.step(20)
        sim.request_phase("east-west-green")
        snapshot = sim.step(10)
        print(snapshot.to_json(indent=2))
"""

from __future__ import annotations

import contextlib
import io
import itertools
import os
import subprocess
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Sequence
from xml.etree import ElementTree

from simulation.adapters.layout import BASIC_INTERSECTION, IntersectionLayout
from simulation.adapters.models import SimulationSnapshot
from simulation.adapters.observers import IntersectionObserver, ThroughputTracker, VehicleReader
from simulation.config import PassengerAssumptions
from simulation.controllers.safety import ConflictMatrix, SafetyTimings, SignalPhase
from simulation.controllers.signal_controller import PhaseRequestResult, SafeSignalController
# Reuse the B02 binary discovery and NumPy-free TraCI import unchanged.
from simulation.run_simulation import DEFAULT_CONFIG, _import_traci, _sumo_binary


_labels = itertools.count()


class SimulationNotRunningError(RuntimeError):
    pass


@dataclass(frozen=True)
class SimulationSettings:
    config_path: Path = DEFAULT_CONFIG
    seed: int = 42
    gui: bool = False
    # Optional hard stop passed to SUMO as --end; None keeps the sumocfg value.
    end_time_s: float | None = None
    layout: IntersectionLayout = BASIC_INTERSECTION
    passengers: PassengerAssumptions = field(default_factory=PassengerAssumptions)
    timings: SafetyTimings = field(default_factory=SafetyTimings)
    extra_args: tuple[str, ...] = ()
    connect_retry_interval_s: float | None = None


class TraciSignalBackend:
    """:class:`SignalBackend` implementation backed by ``conn.trafficlight``."""

    def __init__(self, conn: Any, tls_id: str) -> None:
        self.conn = conn
        self.tls_id = tls_id

    def program_phases(self) -> Sequence[SignalPhase]:
        tls = self.conn.trafficlight
        program_id = tls.getProgram(self.tls_id)
        logic = next(
            logic for logic in tls.getAllProgramLogics(self.tls_id) if logic.programID == program_id
        )
        return [
            SignalPhase(index=i, name=phase.name or f"phase-{i}", state=phase.state, duration_s=float(phase.duration))
            for i, phase in enumerate(logic.phases)
        ]

    def current_program_phase(self) -> tuple[int, float]:
        tls = self.conn.trafficlight
        return tls.getPhase(self.tls_id), float(tls.getSpentDuration(self.tls_id))

    def apply_state(self, state: str) -> None:
        # Switches SUMO to an "online" program that holds this state until
        # the controller sets the next one.
        self.conn.trafficlight.setRedYellowGreenState(self.tls_id, state)


def net_file_from_config(config_path: Path) -> Path:
    root = ElementTree.parse(config_path).getroot()
    net = root.find("input/net-file")
    if net is None or not net.get("value"):
        raise ValueError(f"{config_path} has no input/net-file")
    return (config_path.parent / net.get("value", "")).resolve()


class SumoSimulation:
    """Start, step, observe, reset and close one SUMO simulation."""

    def __init__(self, settings: SimulationSettings | None = None) -> None:
        self.settings = settings or SimulationSettings()
        self._traci: Any = None
        self._conn: Any = None
        self._label = ""
        self._step = 0
        self._departed = 0
        self._arrived = 0
        self._signals: SafeSignalController | None = None
        self._vehicles: VehicleReader | None = None
        self._observer: IntersectionObserver | None = None
        self._throughput = ThroughputTracker(self.settings.layout)
        self._conflicts: ConflictMatrix | None = None

    # -- lifecycle ---------------------------------------------------------

    @property
    def is_running(self) -> bool:
        return self._conn is not None

    def start(self) -> SimulationSnapshot:
        if self.is_running:
            raise RuntimeError("simulation already running; call reset() or close() first")
        settings = self.settings
        config_path = Path(settings.config_path).expanduser().resolve()
        if not config_path.is_file():
            raise FileNotFoundError(f"SUMO configuration does not exist: {config_path}")
        if self._conflicts is None:
            self._conflicts = ConflictMatrix.from_net_file(
                net_file_from_config(config_path), settings.layout.tls_id, settings.layout.junction_id
            )

        binary = _sumo_binary(settings.gui)
        os.environ["SUMO_HOME"] = str(Path(binary).resolve().parent.parent)
        self._traci = _import_traci()
        command = [
            binary, "-c", str(config_path),
            "--seed", str(settings.seed),
            "--no-step-log", "--duration-log.disable",
        ]
        if settings.end_time_s is not None:
            command += ["--end", str(settings.end_time_s)]
        if settings.gui:
            command += ["--start", "true", "--quit-on-end"]
        command += list(settings.extra_args)

        self._label = f"trafficmind-{os.getpid()}-{next(_labels)}"
        # Hide TraCI's transient "could not connect" retry notice.
        with contextlib.redirect_stdout(io.StringIO()):
            if settings.connect_retry_interval_s is None:
                self._traci.start(command, label=self._label)
                self._conn = self._traci.getConnection(self._label)
            else:
                self._conn = self._start_with_short_retries(command, settings.connect_retry_interval_s)

        try:
            self._step = self._departed = self._arrived = 0
            self._throughput.reset()
            layout = settings.layout
            self._vehicles = VehicleReader(self._conn, layout, settings.passengers)
            self._observer = IntersectionObserver(self._conn, layout)
            self._signals = SafeSignalController(
                TraciSignalBackend(self._conn, layout.tls_id), self._conflicts, layout.tls_id, settings.timings
            )
            self._vehicles.refresh()
        except Exception:
            self.close()
            raise
        return self.get_state()

    def _start_with_short_retries(self, command: list[str], interval_s: float) -> Any:
        """Start the same SUMO binary, polling its local TraCI port more often."""
        traci = self._traci
        port = traci.getFreeSocketPort()
        process = subprocess.Popen([*command, "--remote-port", str(port)])
        try:
            return traci.connect(port=port, proc=process, label=self._label,
                                 numRetries=max(1, int(5 / interval_s)), waitBetweenRetries=interval_s)
        except BaseException:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            raise

    def step(self, steps: int = 1) -> SimulationSnapshot:
        """Advance ``steps`` simulation steps and return the new state."""

        if steps < 1:
            raise ValueError("steps must be >= 1")
        conn = self._require_conn()
        try:
            for _ in range(steps):
                self.signals.update(self.time)
                conn.simulationStep()
                self._step += 1
                self._departed += conn.simulation.getDepartedNumber()
                self._arrived += conn.simulation.getArrivedNumber()
                self._vehicles.refresh()
                self._track_throughput()
        except self._traci.exceptions.FatalTraCIError:
            # SUMO is gone; the connection object is unusable now.
            self._drop_connection()
            raise
        return self.get_state()

    def reset(self, seed: int | None = None) -> SimulationSnapshot:
        """Restart SUMO from t=0, optionally with a new seed."""

        self.close()
        if seed is not None:
            self.settings = replace(self.settings, seed=seed)
        return self.start()

    def close(self) -> None:
        """Close the connection and SUMO; safe to call any number of times."""

        if self._conn is None:
            return
        try:
            self._conn.close()
        except (self._traci.exceptions.FatalTraCIError, self._traci.exceptions.TraCIException, OSError):
            pass
        finally:
            self._drop_connection()

    def __enter__(self) -> SumoSimulation:
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    # -- state -------------------------------------------------------------

    @property
    def time(self) -> float:
        return float(self._require_conn().simulation.getTime())

    @property
    def signals(self) -> SafeSignalController:
        self._require_conn()
        assert self._signals is not None
        return self._signals

    def request_phase(self, phase: int | str) -> PhaseRequestResult:
        """Ask the safety layer to switch to a green phase (index or name)."""

        return self.signals.request_phase(phase, self.time)

    def get_state(self) -> SimulationSnapshot:
        conn = self._require_conn()
        assert self._vehicles is not None and self._observer is not None
        now = self.time
        vehicles = self._vehicles.read_all()
        intersection = self._observer.observe(vehicles, self.signals.current(now), self._throughput.state())
        return SimulationSnapshot(
            time_s=now,
            step=self._step,
            seed=self.settings.seed,
            departed_vehicles=self._departed,
            arrived_vehicles=self._arrived,
            active_vehicles=len(vehicles),
            vehicles=vehicles,
            intersection=intersection,
            pending_vehicles=len(pending := tuple(conn.simulation.getPendingVehicles())),
            pending_vehicle_ids=pending,
        )

    # -- internals ---------------------------------------------------------

    def _track_throughput(self) -> None:
        assert self._vehicles is not None
        vehicles = self._vehicles.read_all()
        self._throughput.update(
            {v.vehicle_id: v.road_id for v in vehicles},
            {v.vehicle_id: v.passengers for v in vehicles},
        )

    def _require_conn(self) -> Any:
        if self._conn is None:
            raise SimulationNotRunningError("simulation is not running; call start() first")
        return self._conn

    def _drop_connection(self) -> None:
        self._conn = None
        self._signals = self._vehicles = self._observer = None
