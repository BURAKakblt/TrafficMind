"""TrafficMind FastAPI application (B09).

Run locally::

    .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000

OpenAPI docs: http://127.0.0.1:8000/docs
"""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api import catalog, experiments, network, simulation, system
from backend.core.config import API_VERSION, Settings
from backend.core.errors import install_error_handlers
from backend.core.logging import configure_logging
from backend.services.simulation_manager import SimulationManager
from backend.websocket import routes as websocket_routes
from backend.websocket.hub import ConnectionHub


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    log = configure_logging()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        manager = SimulationManager(settings)
        hub = ConnectionHub(settings.ws_queue_size)
        hub.bind(asyncio.get_running_loop())
        manager.add_listener(hub.publish_threadsafe)
        manager.start_worker()
        app.state.manager, app.state.hub = manager, hub
        log.info("backend started")
        try:
            yield
        finally:
            # Close SUMO and the TraCI connection before the process exits.
            await asyncio.to_thread(manager.shutdown)
            await hub.close()
            log.info("backend stopped")

    app = FastAPI(
        title="TrafficMind API",
        version=API_VERSION,
        description="Human-centred traffic signal control: simulation, controllers, live data and experiments.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["*"],
        allow_headers=["*"],
    )
    install_error_handlers(app)
    for module in (system, catalog, simulation, experiments, network):
        app.include_router(module.router)
    app.include_router(websocket_routes.router)

    @app.get("/health", tags=["system"], include_in_schema=False)
    def legacy_health() -> dict[str, str]:
        """B01 endpoint, kept for compatibility; use /api/health."""
        return {"status": "ok", "stage": "B09"}

    return app


app = create_app()
