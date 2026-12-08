from __future__ import annotations

from fastapi import APIRouter

from backend.schemas.network import NetworkGeometry
from backend.services.network import network_geometry

router = APIRouter(prefix="/api", tags=["network"])


@router.get("/network", response_model=NetworkGeometry)
def network() -> NetworkGeometry:
    """Real SUMO intersection geometry (coordinates in metres, y north)."""
    return network_geometry()
