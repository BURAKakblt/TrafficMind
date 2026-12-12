from __future__ import annotations

from fastapi import APIRouter, Body, Depends, Request
from starlette.concurrency import run_in_threadpool

from backend.api.deps import browser_origin_allowed, get_manager
from backend.core.errors import NotFoundError, OriginNotAllowedError
from backend.schemas.simulation import (
    MetricsResponse,
    ResetRequest,
    SimulationFrame,
    SimulationStartRequest,
    SimulationStatus,
    SpeedRequest,
)
from backend.services.catalog import build_plan
from backend.services.simulation_manager import SimulationManager

async def require_control_origin(request: Request) -> None:
    if request.method in {"POST", "PATCH"} and not browser_origin_allowed(request):
        raise OriginNotAllowedError("browser origin is not allowed to control the simulation")


router = APIRouter(prefix="/api/simulation", tags=["simulation"], dependencies=[Depends(require_control_origin)])

CONFLICT = {409: {"description": "not allowed in the current state, or controller unavailable"}}


@router.post("/start", response_model=SimulationStatus, responses={**CONFLICT, 422: {"description": "invalid parameters"}})
async def start(request: SimulationStartRequest, manager: SimulationManager = Depends(get_manager)) -> SimulationStatus:
    """Start a new run; refused (409) while another run is running or paused."""
    plan = await run_in_threadpool(build_plan, request)
    return await manager.call("start", plan=plan)


@router.post("/pause", response_model=SimulationStatus, responses=CONFLICT)
async def pause(manager: SimulationManager = Depends(get_manager)) -> SimulationStatus:
    return await manager.call("pause")


@router.post("/resume", response_model=SimulationStatus, responses=CONFLICT)
async def resume(manager: SimulationManager = Depends(get_manager)) -> SimulationStatus:
    return await manager.call("resume")


@router.post("/stop", response_model=SimulationStatus, responses=CONFLICT)
async def stop(manager: SimulationManager = Depends(get_manager)) -> SimulationStatus:
    """Stop and close SUMO; the final metrics stay available."""
    return await manager.call("stop")


@router.post("/reset", response_model=SimulationStatus, responses=CONFLICT)
async def reset(request: ResetRequest = Body(default_factory=ResetRequest),
                manager: SimulationManager = Depends(get_manager)) -> SimulationStatus:
    """Close any run and return to idle; ``restart`` starts the last configuration again."""
    return await manager.call("reset", restart=request.restart)


@router.patch("/speed", response_model=SimulationStatus)
async def speed(request: SpeedRequest, manager: SimulationManager = Depends(get_manager)) -> SimulationStatus:
    """Real-time playback speed only; physics and metrics are unaffected."""
    return await manager.call("speed", speed=request.speed)


@router.get("/status", response_model=SimulationStatus)
def status(manager: SimulationManager = Depends(get_manager)) -> SimulationStatus:
    return manager.status()


@router.get("/state", response_model=SimulationFrame, responses={404: {"description": "no simulation data yet"}})
def state(manager: SimulationManager = Depends(get_manager)) -> SimulationFrame:
    """Latest live frame (same payload as WebSocket 'frame' messages)."""
    frame = manager.latest_frame()
    if frame is None:
        raise NotFoundError("no simulation data yet; start a simulation first")
    return frame


@router.get("/metrics", response_model=MetricsResponse)
async def metrics(manager: SimulationManager = Depends(get_manager)) -> MetricsResponse:
    """B07 metric report of the current run, or the final one after completion/stop."""
    return await manager.call("metrics")
