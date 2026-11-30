"""Real-time WebSocket manager and /ws/dashboard endpoint for Aegis."""

from __future__ import annotations

import asyncio
import threading
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, status

from backend.auth import TokenError, decode_access_token

ALLOWED_WS_EVENTS = frozenset(
    {
        "zone.count_updated",
        "capacity.alert",
        "incident.state_changed",
        "camera.health_changed",
        "responder.location_updated",
    }
)


class DashboardWebSocketManager:
    """Thread-safe WebSocket connection manager for live dashboard broadcasts."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._connections: list[WebSocket] = []
        self._loop: asyncio.AbstractEventLoop | None = None

    async def connect(self, websocket: WebSocket) -> None:
        """Accept a WebSocket client and register it for broadcasts."""
        await websocket.accept()
        loop = asyncio.get_running_loop()
        with self._lock:
            self._loop = loop
            if websocket not in self._connections:
                self._connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket client from active broadcasts."""
        with self._lock:
            self._connections = [ws for ws in self._connections if ws is not websocket]

    def active_count(self) -> int:
        """Return the number of currently connected dashboard clients."""
        with self._lock:
            return len(self._connections)

    async def broadcast_json(self, payload: dict[str, Any]) -> None:
        """Send a JSON payload to all connected WebSocket clients."""
        with self._lock:
            targets = list(self._connections)
        stale: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_json(payload)
            except Exception:
                stale.append(ws)
        if stale:
            with self._lock:
                self._connections = [ws for ws in self._connections if ws not in stale]

    async def emit(
        self,
        event: str,
        data: dict[str, Any],
        ts: datetime | None = None,
    ) -> dict[str, Any]:
        """Broadcast a structured envelope `{event, ts, data}` to all clients."""
        timestamp = (ts or datetime.now(timezone.utc)).astimezone(timezone.utc).isoformat()
        envelope: dict[str, Any] = {
            "event": event,
            "ts": timestamp,
            "data": data,
        }
        await self.broadcast_json(envelope)
        return envelope

    def emit_sync(
        self,
        event: str,
        data: dict[str, Any],
        ts: datetime | None = None,
    ) -> None:
        """Broadcast an event from a synchronous route handler if a loop is active."""
        with self._lock:
            loop = self._loop
            has_clients = bool(self._connections)
        if loop is None or not has_clients or loop.is_closed():
            return
        future = asyncio.run_coroutine_threadsafe(self.emit(event, data, ts), loop)
        future.result(timeout=2.0)

    def clear(self) -> None:
        """Reset tracked connections (for testing)."""
        with self._lock:
            self._connections.clear()
            self._loop = None


_DEFAULT_WS_MANAGER = DashboardWebSocketManager()


def get_ws_manager() -> DashboardWebSocketManager:
    """Return the process-wide DashboardWebSocketManager."""
    return _DEFAULT_WS_MANAGER


router = APIRouter(tags=["websocket"])


@router.websocket("/ws/dashboard")
async def dashboard_websocket(websocket: WebSocket) -> None:
    """Authenticated real-time dashboard WebSocket stream."""
    token = websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
    if not token:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return
    try:
        decode_access_token(token)
    except TokenError:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    manager = get_ws_manager()
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)
