"""Single owner of the running simulation.

All SUMO/TraCI work happens on one worker thread.  API handlers never touch
TraCI: they put a command on a queue and await its result
(``SimulationManager.call``), so the FastAPI event loop is never blocked and
the TraCI connection is never used concurrently.  The worker publishes an
immutable status and the latest live frame under a lock, and notifies
listeners (the WebSocket hub) about frames and state changes.

States: idle -> running <-> paused -> stopped | completed | error.  Only one
simulation is active at a time; start is refused while one is running or
paused.  ``speed`` only changes real-time pacing (simulated seconds per real
second); SUMO's step length and every metric stay the same.
"""

from __future__ import annotations

import asyncio
import queue
import threading
import time
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable

from backend.core.config import Settings
from backend.core.errors import ApiError, ConflictError, SimulationFailedError
from backend.core.logging import get_logger
from backend.schemas.simulation import (
    AmbulanceFrame,
    ApproachFrame,
    CumulativeMetrics,
    InstantMetrics,
    MetricsResponse,
    PassengerAssumptionsModel,
    SignalFrame,
    SimulationConfig,
    SimulationFrame,
    SimulationState,
    SimulationStatus,
    ThroughputFrame,
    VehicleFrame,
)
from backend.schemas.websocket import CompletedPayload, ErrorPayload, MessageType, StatusPayload
from backend.services.catalog import RunPlan
from simulation.controllers.emergency import EmergencyPriorityConfig
from simulation.controllers.registry import create_controller
from simulation.controllers.runner import ControlledSession
from simulation.metrics.definitions import is_halting
from simulation.scenarios import build_settings, materialize, planned_demand

log = get_logger("simulation")

Listener = Callable[[MessageType, Any], None]
ACTIVE = (SimulationState.RUNNING, SimulationState.PAUSED)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


@dataclass
class _Command:
    name: str
    kwargs: dict[str, Any] = field(default_factory=dict)
    future: Future = field(default_factory=Future)


class SimulationManager:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or Settings()
        self._commands: queue.Queue[_Command] = queue.Queue()
        self._lock = threading.Lock()
        self._listeners: list[Listener] = []
        self._thread: threading.Thread | None = None

        # Worker-owned state (only touched on the worker thread).
        self._session: ControlledSession | None = None
        self._plan: RunPlan | None = None
        self._config: SimulationConfig | None = None
        self._next_step_at = 0.0
        self._last_frame_at = 0.0
        self._final_report: dict[str, Any] | None = None

        # Published state (read from any thread under the lock).
        self._state = SimulationState.IDLE
        self._speed = 1.0
        self._error: str | None = None
        self._started_at: str | None = None
        self._finished_at: str | None = None
        self._time_s: float | None = None
        self._step: int | None = None
        self._frame: SimulationFrame | None = None

    # -- lifecycle --------------------------------------------------------------

    def start_worker(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="trafficmind-simulation", daemon=True)
            self._thread.start()

    def shutdown(self, timeout: float = 10.0) -> None:
        """Close SUMO and stop the worker; safe to call more than once."""

        if self._thread is None:
            return
        command = _Command("shutdown")
        self._commands.put(command)
        self._thread.join(timeout)
        if self._thread.is_alive():
            log.error("simulation worker did not stop within %.0fs", timeout)
        self._thread = None

    @property
    def worker_alive(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def session_open(self) -> bool:
        return self._session is not None

    def add_listener(self, listener: Listener) -> None:
        self._listeners.append(listener)

    # -- API side -----------------------------------------------------------------

    def submit(self, name: str, **kwargs: Any) -> Future:
        if not self.worker_alive:
            raise SimulationFailedError("simulation worker is not running")
        command = _Command(name, kwargs)
        self._commands.put(command)
        return command.future

    async def call(self, name: str, **kwargs: Any) -> Any:
        future = self.submit(name, **kwargs)
        try:
            return await asyncio.wait_for(asyncio.wrap_future(future), self.settings.command_timeout_s)
        except asyncio.TimeoutError:
            raise SimulationFailedError(f"simulation worker did not answer {name!r} in time") from None

    def status(self) -> SimulationStatus:
        with self._lock:
            duration = self._config.duration_s if self._config else None
            progress = None
            if duration and self._time_s is not None:
                progress = round(min(self._time_s / duration, 1.0), 4)
            return SimulationStatus(
                state=self._state, speed=self._speed, time_s=self._time_s, step=self._step,
                duration_s=duration, progress=progress, config=self._config, error=self._error,
                started_at=self._started_at, finished_at=self._finished_at,
            )

    def latest_frame(self) -> SimulationFrame | None:
        with self._lock:
            return self._frame

    # -- worker -------------------------------------------------------------------

    def _run(self) -> None:
        log.info("simulation worker started")
        while True:
            timeout = 0.5
            if self._state is SimulationState.RUNNING:
                timeout = max(0.0, self._next_step_at - time.monotonic())
            try:
                command = self._commands.get(timeout=timeout)
            except queue.Empty:
                command = None
            if command is not None:
                if command.name == "shutdown":
                    self._close_session()
                    command.future.set_result(None)
                    break
                self._execute(command)
                continue
            if self._state is SimulationState.RUNNING and time.monotonic() >= self._next_step_at:
                self._advance()
        log.info("simulation worker stopped")

    def _execute(self, command: _Command) -> None:
        # Skip commands whose caller already gave up; once running, the future
        # can no longer be cancelled, so setting its result below cannot fail
        # and kill the worker.
        if not command.future.set_running_or_notify_cancel():
            return
        handler = getattr(self, f"_cmd_{command.name}", None)
        try:
            if handler is None:
                raise ApiError(f"unknown command {command.name!r}")
            command.future.set_result(handler(**command.kwargs))
        except ApiError as exc:
            command.future.set_exception(exc)
        except Exception as exc:  # unexpected: never kill the worker
            log.exception("command %s failed", command.name)
            command.future.set_exception(SimulationFailedError(f"{type(exc).__name__}: {exc}"))

    def _set(self, **values: Any) -> None:
        with self._lock:
            for key, value in values.items():
                setattr(self, f"_{key}", value)

    def _emit(self, kind: MessageType, payload: Any) -> None:
        for listener in list(self._listeners):
            try:
                listener(kind, payload)
            except Exception:
                log.exception("listener failed")

    def _emit_status(self, event: str) -> SimulationStatus:
        status = self.status()
        self._emit(MessageType.STATUS, StatusPayload(status=status, event=event))
        return status

    # -- commands (worker thread) ---------------------------------------------------

    def _cmd_start(self, plan: RunPlan) -> SimulationStatus:
        if self._state in ACTIVE:
            raise ConflictError(f"a simulation is already {self._state.value}; stop or reset it first")
        self._close_session()
        scenario = plan.scenario
        try:
            files = materialize(scenario)
            controller = create_controller(plan.controller_id, plan.controller_params)
            session = ControlledSession(
                build_settings(scenario),
                controller,
                EmergencyPriorityConfig() if plan.ambulance_priority else None,
                planned_demand(scenario),
            )
            session.start()
        except Exception as exc:
            log.exception("simulation start failed")
            self._set(state=SimulationState.ERROR, error=f"start failed: {exc}", finished_at=_now())
            self._emit(MessageType.ERROR, ErrorPayload(status=self.status(), message=str(exc)))
            raise SimulationFailedError(f"simulation could not start: {exc}") from None

        self._session, self._plan, self._final_report = session, plan, None
        self._config = SimulationConfig(
            scenario_id=scenario.scenario_id, controller_id=plan.controller_id, seed=scenario.seed,
            duration_s=scenario.duration_s, ambulance_priority=plan.ambulance_priority,
            density=scenario.density, passengers=PassengerAssumptionsModel(**scenario.passengers.as_dict()),
            controller_params=controller.parameters(), demand_fingerprint=files.fingerprint,
        )
        self._next_step_at = time.monotonic()
        self._set(state=SimulationState.RUNNING, speed=plan.speed, error=None, started_at=_now(),
                  finished_at=None, time_s=session.snapshot.time_s, step=session.snapshot.step)
        self._publish_frame(force=True)
        log.info("started %s with %s (seed %s)", scenario.scenario_id, plan.controller_id, scenario.seed)
        return self._emit_status("started")

    def _cmd_pause(self) -> SimulationStatus:
        if self._state is not SimulationState.RUNNING:
            raise ConflictError(f"cannot pause in state {self._state.value}")
        self._set(state=SimulationState.PAUSED)
        self._publish_frame(force=True)
        return self._emit_status("paused")

    def _cmd_resume(self) -> SimulationStatus:
        if self._state is not SimulationState.PAUSED:
            raise ConflictError(f"cannot resume in state {self._state.value}")
        self._next_step_at = time.monotonic()
        self._set(state=SimulationState.RUNNING)
        return self._emit_status("resumed")

    def _cmd_stop(self) -> SimulationStatus:
        if self._state not in ACTIVE:
            raise ConflictError(f"cannot stop in state {self._state.value}")
        self._finish(SimulationState.STOPPED)
        return self._emit_status("stopped")

    def _cmd_reset(self, restart: bool = False) -> SimulationStatus:
        plan = self._plan
        self._close_session()
        self._final_report = None
        self._set(state=SimulationState.IDLE, error=None, time_s=None, step=None, frame=None,
                  started_at=None, finished_at=None)
        status = self._emit_status("reset")
        if restart:
            if plan is None:
                raise ConflictError("nothing to restart: no simulation has been started yet")
            return self._cmd_start(plan)
        return status

    def _cmd_speed(self, speed: float) -> SimulationStatus:
        self._next_step_at = time.monotonic()
        self._set(speed=speed)
        return self._emit_status("speed_changed")

    def _cmd_metrics(self) -> MetricsResponse:
        report = self._session.report().to_dict() if self._session is not None else self._final_report
        return MetricsResponse(
            state=self._state, time_s=self._time_s,
            final=self._state in (SimulationState.COMPLETED, SimulationState.STOPPED),
            report=report,
        )

    # -- stepping -----------------------------------------------------------------

    def _advance(self) -> None:
        session = self._session
        assert session is not None and self._config is not None
        intervention_count = len(session.fairness_interventions)
        try:
            snapshot = session.step()
        except Exception as exc:
            log.exception("simulation step failed")
            self._close_session()
            self._set(state=SimulationState.ERROR, error=f"{type(exc).__name__}: {exc}", finished_at=_now())
            self._emit(MessageType.ERROR, ErrorPayload(status=self.status(), message=str(exc)))
            return
        if len(session.fairness_interventions) > intervention_count:
            log.info("fairness intervention %s", session.fairness_interventions[-1].to_json())
        self._set(time_s=snapshot.time_s, step=snapshot.step)
        if snapshot.time_s >= self._config.duration_s - 1e-9:
            self._finish(SimulationState.COMPLETED)
            status = self.status()
            self._emit(MessageType.COMPLETED, CompletedPayload(status=status, report=self._final_report or {}))
            log.info("simulation completed at t=%.0fs", snapshot.time_s)
            return
        self._publish_frame()
        # Pace in real time; after a long stall restart the clock instead of
        # catching up in a burst.
        interval = 1.0 / self._speed
        self._next_step_at = max(self._next_step_at + interval, time.monotonic() - interval)

    def _finish(self, state: SimulationState) -> None:
        if self._session is not None:
            self._publish_frame(force=True)
            self._final_report = self._session.report().to_dict()
        self._close_session()
        self._set(state=state, finished_at=_now())

    def _close_session(self) -> None:
        if self._session is not None:
            try:
                self._session.close()
            except Exception:
                log.exception("closing the SUMO session failed")
            self._session = None

    def _publish_frame(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and now - self._last_frame_at < 1.0 / self.settings.max_frame_rate_hz:
            return
        self._last_frame_at = now
        frame = self._build_frame()
        self._set(frame=frame)
        self._emit(MessageType.FRAME, frame)

    def _build_frame(self) -> SimulationFrame:
        session = self._session
        assert session is not None
        snapshot, collector = session.snapshot, session.collector
        intersection = snapshot.intersection
        priority_vehicle = session.priority_vehicle
        positions = {v.vehicle_id: v for v in snapshot.vehicles}
        totals = collector.totals()
        halted = [v for v in snapshot.vehicles if is_halting(v.speed_mps)]
        signal = intersection.signal
        throughput = intersection.throughput
        return SimulationFrame(
            time_s=snapshot.time_s,
            step=snapshot.step,
            state=self._state,
            speed=self._speed,
            vehicles=[
                VehicleFrame(
                    id=v.vehicle_id, type=v.vehicle_type, vehicle_class=v.vehicle_class, x=v.x, y=v.y,
                    heading_deg=v.heading_deg, speed_mps=v.speed_mps, passengers=v.passengers,
                    waiting_time_s=v.waiting_time_s, accumulated_waiting_s=collector.waiting_of(v.vehicle_id),
                    road_id=v.road_id, lane_id=v.lane_id, approach=v.approach,
                )
                for v in snapshot.vehicles
            ],
            signal=SignalFrame(
                tls_id=signal.tls_id, mode=signal.mode.value, kind=signal.kind.value,
                phase_index=signal.phase_index, phase_name=signal.phase_name, state=signal.state,
                elapsed_s=signal.elapsed_s, duration_s=signal.duration_s,
                target_phase_index=signal.target_phase_index, pending_phase_index=signal.pending_phase_index,
            ),
            approaches={
                name: ApproachFrame(
                    vehicle_count=a.vehicle_count, passenger_count=a.passenger_count,
                    queue_vehicles=a.queue_vehicles, queue_length_m=a.queue_length_m,
                    max_waiting_time_s=a.max_waiting_time_s,
                )
                for name, a in intersection.approaches.items()
            },
            ambulances=[
                AmbulanceFrame(
                    id=a.vehicle_id,
                    x=positions[a.vehicle_id].x if a.vehicle_id in positions else None,
                    y=positions[a.vehicle_id].y if a.vehicle_id in positions else None,
                    approach=a.approach, stage=a.stage.value, exit_approach=a.exit_approach,
                    distance_to_stop_line_m=a.distance_to_stop_line_m, speed_mps=a.speed_mps,
                    waiting_time_s=a.waiting_time_s, priority_active=a.vehicle_id == priority_vehicle,
                )
                for a in intersection.ambulances
            ],
            priority_vehicle=priority_vehicle,
            policy_decision=session.last_policy_decision.to_dict() if session.last_policy_decision else None,
            fairness_interventions=len(session.fairness_interventions),
            throughput=ThroughputFrame(
                crossed_vehicles=throughput.vehicles_total, crossed_passengers=throughput.passengers_total,
                crossed_vehicles_by_approach=dict(throughput.vehicles_by_approach),
                crossed_passengers_by_approach=dict(throughput.passengers_by_approach),
            ),
            instant=InstantMetrics(
                active_vehicles=len(snapshot.vehicles),
                active_passengers=sum(v.passengers for v in snapshot.vehicles),
                halted_vehicles=len(halted),
                halted_passengers=sum(v.passengers for v in halted),
                queue_vehicles=sum(a.queue_vehicles for a in intersection.approaches.values()),
                blocked_vehicles=len(snapshot.pending_vehicle_ids),
            ),
            cumulative=CumulativeMetrics(
                departed_vehicles=snapshot.departed_vehicles,
                completed_vehicles=totals.completed_vehicles,
                completed_passengers=totals.completed_passengers,
                vehicle_waiting_s=round(totals.vehicle_waiting_s, 3),
                person_waiting_s=round(totals.person_waiting_s, 3),
                max_vehicle_waiting_s=totals.max_vehicle_waiting_s,
                blocked_vehicle_seconds=round(totals.blocked_vehicle_seconds, 3),
                green_switches=session.switches,
            ),
        )
