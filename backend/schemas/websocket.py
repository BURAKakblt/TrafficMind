"""Versioned WebSocket messages sent on /ws/simulation.

Every message is an envelope ``{"schema_version", "type", "sequence",
"sent_at", "payload"}``; ``type`` selects the payload model.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from backend.schemas.simulation import SimulationFrame, SimulationStatus


class MessageType(StrEnum):
    HELLO = "hello"  # first message on every connection
    STATUS = "status"  # state, speed or configuration changed
    FRAME = "frame"  # live simulation data (rate limited)
    COMPLETED = "completed"  # run reached its duration; final metrics
    ERROR = "error"  # the simulation failed
    PONG = "pong"  # reply to a client {"type": "ping"}


class HelloPayload(BaseModel):
    status: SimulationStatus
    frame: SimulationFrame | None


class StatusPayload(BaseModel):
    status: SimulationStatus
    event: str


class CompletedPayload(BaseModel):
    status: SimulationStatus
    report: dict[str, Any]


class ErrorPayload(BaseModel):
    status: SimulationStatus
    message: str


class Envelope(BaseModel):
    schema_version: str
    type: MessageType
    sequence: int
    sent_at: str
    payload: HelloPayload | StatusPayload | SimulationFrame | CompletedPayload | ErrorPayload | dict[str, Any]
