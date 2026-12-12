"""WebSocket endpoint: /ws/simulation (message schema: backend/schemas/websocket.py)."""

from __future__ import annotations

from fastapi import APIRouter, WebSocket

from backend.api.deps import browser_origin_allowed

router = APIRouter()


@router.websocket("/ws/simulation")
async def simulation_stream(websocket: WebSocket) -> None:
    if not browser_origin_allowed(websocket):
        await websocket.close(code=1008)
        return
    app = websocket.app
    await app.state.hub.serve(websocket, app.state.manager)
