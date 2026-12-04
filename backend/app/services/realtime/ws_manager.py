from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from fastapi import WebSocket


class WebSocketManager:
    """
    In-process authenticated WebSocket connection manager keyed by (user_id, workspace_id).

    Prototype Single-Instance Scope:
    All active socket references live in local process memory for single-worker hackathon runs.
    Deploying multiple backend worker processes / replicas requires replacing local fan-out with a
    shared pub/sub broker (e.g., Redis Pub/Sub or PostgreSQL LISTEN/NOTIFY).
    """

    def __init__(self) -> None:
        self._connections: dict[tuple[str, str], set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()

    async def connect(self, websocket: WebSocket, *, user_id: str, workspace_id: str) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[(user_id, workspace_id)].add(websocket)

    async def disconnect(self, websocket: WebSocket, *, user_id: str, workspace_id: str) -> None:
        async with self._lock:
            key = (user_id, workspace_id)
            if key in self._connections:
                self._connections[key].discard(websocket)
                if not self._connections[key]:
                    self._connections.pop(key, None)

    async def active_count(self, *, user_id: str, workspace_id: str) -> int:
        async with self._lock:
            return len(self._connections.get((user_id, workspace_id), set()))

    async def send_to_user_workspace(
        self,
        *,
        user_id: str,
        workspace_id: str,
        payload: dict[str, Any],
    ) -> int:
        async with self._lock:
            sockets = list(self._connections.get((user_id, workspace_id), set()))

        delivered = 0
        dead: list[WebSocket] = []
        for ws in sockets:
            try:
                await ws.send_json(payload)
                delivered += 1
            except Exception:
                dead.append(ws)

        if dead:
            async with self._lock:
                key = (user_id, workspace_id)
                for ws in dead:
                    if key in self._connections:
                        self._connections[key].discard(ws)
                if key in self._connections and not self._connections[key]:
                    self._connections.pop(key, None)

        return delivered


ws_manager = WebSocketManager()
