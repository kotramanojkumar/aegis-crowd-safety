"""Live analytics snapshot, /api/v1/debug/pipeline, and WebSocket telemetry push (/ws/live)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from . import db as db_mod
from .models import AdminAccount
from .routes_auth import get_current_admin
from .security import decode_token
from .vision_bridge import (
    get_live_telemetry,
    get_pipeline_debug_status,
    record_ws_client,
    record_ws_push,
)

router = APIRouter(tags=["live-telemetry"])


@router.get("/api/v1/analytics/live")
def live_analytics(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(db_mod.get_db),
) -> dict:
    return get_live_telemetry(db)


@router.get("/api/v1/debug/pipeline")
def debug_pipeline(db: Session = Depends(db_mod.get_db)) -> dict:
    """Public diagnostic endpoint for the /debug page showing each stage of the thin slice."""
    return get_pipeline_debug_status(db)


@router.websocket("/ws/live")
async def websocket_live(websocket: WebSocket, token: str = Query(default="")) -> None:
    if not token:
        await websocket.close(code=1008)
        return
    try:
        decode_token(token, "access")
    except Exception:
        await websocket.close(code=1008)
        return

    await websocket.accept()
    record_ws_client(1)
    try:
        while True:
            db = db_mod.SessionLocal()
            try:
                payload = get_live_telemetry(db)
            finally:
                db.close()
            await websocket.send_json(
                {
                    "type": "telemetry.update",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "payload": payload,
                }
            )
            record_ws_push()
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        return
    except Exception as exc:
        record_ws_push(str(exc))
    finally:
        record_ws_client(-1)


@router.websocket("/ws/debug")
async def websocket_debug(websocket: WebSocket) -> None:
    """Diagnostic WebSocket for /debug page to verify end-to-end WS push without login."""
    await websocket.accept()
    record_ws_client(1)
    try:
        while True:
            db = db_mod.SessionLocal()
            try:
                status = get_pipeline_debug_status(db)
            finally:
                db.close()
            await websocket.send_json(
                {
                    "type": "debug.update",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "payload": status,
                }
            )
            record_ws_push()
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        return
    except Exception as exc:
        record_ws_push(str(exc))
    finally:
        record_ws_client(-1)
