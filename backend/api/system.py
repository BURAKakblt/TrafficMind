from __future__ import annotations

from functools import lru_cache

from fastapi import APIRouter, Depends

from backend.api.deps import get_manager
from backend.core.config import API_VERSION
from backend.schemas.catalog import HealthResponse
from backend.services.simulation_manager import SimulationManager

router = APIRouter(prefix="/api", tags=["system"])


@lru_cache(maxsize=1)
def _sumo_version() -> str | None:
    from experiments.provenance import sumo_version

    return sumo_version()


@router.get("/health", response_model=HealthResponse)
def health(manager: SimulationManager = Depends(get_manager)) -> HealthResponse:
    """Liveness plus the simulation state; never starts a simulation."""
    return HealthResponse(status="ok", api_version=API_VERSION,
                          simulation_state=manager.status().state.value, sumo_version=_sumo_version())
