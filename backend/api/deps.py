"""Shared dependencies for the routers."""

from __future__ import annotations

from fastapi import Request

from backend.core.config import Settings
from backend.services.simulation_manager import SimulationManager


def get_manager(request: Request) -> SimulationManager:
    return request.app.state.manager


def get_settings(request: Request) -> Settings:
    return request.app.state.settings
