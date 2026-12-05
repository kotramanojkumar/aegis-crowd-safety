"""Live analytics snapshot, /api/v1/debug/pipeline, and WebSocket telemetry push (/ws/live)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from . import db as db_mod
from .models import AdminAccount
from .rbac import assert_venue_access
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
async def websocket_live(
    websocket: WebSocket,
    token: str = Query(default=""),
    venue_id: str | None = Query(default=None),
    last_seq: int = Query(default=0),
) -> None:
    if not token:
        await websocket.close(code=1008)
        return
    try:
        payload_tok = decode_token(token, "access")
    except Exception:
        await websocket.close(code=1008)
        return

    db = db_mod.SessionLocal()
    try:
        admin = db.query(AdminAccount).filter(AdminAccount.username == payload_tok.get("sub")).first()
        if not admin or not getattr(admin, "is_active", True):
            await websocket.close(code=1008)
            return
        eff_venue = venue_id or getattr(admin, "venue_id", None)
        if eff_venue:
            assert_venue_access(db, admin, eff_venue)
    except Exception:
        await websocket.close(code=1008)
        return
    finally:
        db.close()

    await websocket.accept()
    record_ws_client(1)
    seq = max(0, last_seq)
    needs_resync = last_seq > 0
    try:
        while True:
            seq += 1
            db = db_mod.SessionLocal()
            try:
                payload = get_live_telemetry(db)
            finally:
                db.close()
            await asyncio.wait_for(
                websocket.send_json(
                    {
                        "type": "telemetry.update",
                        "seq": seq,
                        "event_version": 2,
                        "venue_id": eff_venue,
                        "resync": needs_resync,
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "payload": payload,
                    }
                ),
                timeout=3.0,
            )
            needs_resync = False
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
