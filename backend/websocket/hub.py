"""Fan-out of simulation messages to WebSocket clients.

Each client has a bounded queue (``ws_queue_size``).  When a slow client's
queue is full the oldest message is dropped, so memory stays bounded and a
slow client never delays the simulation or the other clients.  Messages are
serialised once per broadcast.  The simulation worker thread hands messages
to the event loop with ``call_soon_threadsafe``.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
from datetime import datetime
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from backend.core.config import WS_SCHEMA_VERSION
from backend.core.logging import get_logger
from backend.schemas.websocket import HelloPayload, MessageType
from backend.services.simulation_manager import SimulationManager

log = get_logger("websocket")


class _Client:
    def __init__(self, websocket: WebSocket, size: int) -> None:
        self.websocket = websocket
        self.queue: asyncio.Queue[str] = asyncio.Queue(maxsize=size)
        self.dropped = 0

    def offer(self, text: str) -> None:
        if self.queue.full():
            self.queue.get_nowait()
            self.dropped += 1
        self.queue.put_nowait(text)


class ConnectionHub:
    def __init__(self, queue_size: int = 32) -> None:
        self.queue_size = queue_size
        self._clients: set[_Client] = set()
        self._sequence = 0
        self._loop: asyncio.AbstractEventLoop | None = None

    @property
    def client_count(self) -> int:
        return len(self._clients)

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def encode(self, kind: MessageType, payload: Any) -> str:
        self._sequence += 1
        body = payload.model_dump(mode="json") if isinstance(payload, BaseModel) else payload
        return json.dumps({
            "schema_version": WS_SCHEMA_VERSION,
            "type": kind.value,
            "sequence": self._sequence,
            "sent_at": datetime.now().astimezone().isoformat(timespec="milliseconds"),
            "payload": body,
        }, ensure_ascii=False)

    def publish(self, kind: MessageType, payload: Any) -> None:
        """Event-loop side: queue one message for every client."""

        if not self._clients:
            return
        text = self.encode(kind, payload)
        for client in list(self._clients):
            client.offer(text)

    def publish_threadsafe(self, kind: MessageType, payload: Any) -> None:
        loop = self._loop
        if loop is not None and not loop.is_closed():
            with contextlib.suppress(RuntimeError):  # loop shutting down
                loop.call_soon_threadsafe(self.publish, kind, payload)

    async def serve(self, websocket: WebSocket, manager: SimulationManager) -> None:
        await websocket.accept()
        client = _Client(websocket, self.queue_size)
        # The newcomer first gets the current state, then live messages.
        client.offer(self.encode(MessageType.HELLO,
                                 HelloPayload(status=manager.status(), frame=manager.latest_frame())))
        self._clients.add(client)
        sender = asyncio.create_task(self._send(client))
        log.info("websocket client connected (%d total)", len(self._clients))
        try:
            while True:
                text = await websocket.receive_text()
                with contextlib.suppress(ValueError, AttributeError):
                    if json.loads(text).get("type") == "ping":
                        client.offer(self.encode(MessageType.PONG, {}))
        except WebSocketDisconnect:
            pass
        finally:
            self._clients.discard(client)
            sender.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await sender
            log.info("websocket client disconnected (%d left, %d messages dropped)", len(self._clients), client.dropped)

    async def _send(self, client: _Client) -> None:
        try:
            while True:
                await client.websocket.send_text(await client.queue.get())
        except (WebSocketDisconnect, RuntimeError):
            pass

    async def close(self) -> None:
        for client in list(self._clients):
            with contextlib.suppress(Exception):
                await client.websocket.close(code=1001)
        self._clients.clear()
