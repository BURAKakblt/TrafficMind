"""Shared dependencies for the routers."""

from __future__ import annotations

from fastapi import Request
from starlette.requests import HTTPConnection

from backend.core.config import Settings
from backend.services.simulation_manager import SimulationManager


def get_manager(request: Request) -> SimulationManager:
    return request.app.state.manager


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def browser_origin_allowed(connection: HTTPConnection) -> bool:
    origin = connection.headers.get("origin")
    return origin is None or origin in connection.app.state.settings.cors_origins
