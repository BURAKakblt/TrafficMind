"""Backend settings, read once from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from experiments.store import RESULTS_ROOT

API_VERSION = "0.9.0"
WS_SCHEMA_VERSION = "1"

# Frontend development servers and the local OpenAPI UI.
DEFAULT_CORS_ORIGINS = (
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
)


def _origins() -> tuple[str, ...]:
    raw = os.environ.get("TRAFFICMIND_CORS_ORIGINS")
    return tuple(o.strip() for o in raw.split(",") if o.strip()) if raw else DEFAULT_CORS_ORIGINS


@dataclass(frozen=True)
class Settings:
    cors_origins: tuple[str, ...] = field(default_factory=_origins)
    results_root: Path = field(
        default_factory=lambda: Path(os.environ.get("TRAFFICMIND_RESULTS_ROOT", RESULTS_ROOT))
    )
    # Live frames per second sent to WebSocket clients (simulation runs
    # independently of this rate).
    max_frame_rate_hz: float = 10.0
    # Per-client outgoing queue; when full the oldest message is dropped.
    ws_queue_size: int = 32
    # How long an API call waits for the simulation worker.
    command_timeout_s: float = 30.0
    min_speed: float = 0.1
    max_speed: float = 100.0
