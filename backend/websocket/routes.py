"""WebSocket endpoint: /ws/simulation (message schema: backend/schemas/websocket.py)."""

from __future__ import annotations

from fastapi import APIRouter, WebSocket

router = APIRouter()


@router.websocket("/ws/simulation")
async def simulation_stream(websocket: WebSocket) -> None:
    app = websocket.app
    await app.state.hub.serve(websocket, app.state.manager)
