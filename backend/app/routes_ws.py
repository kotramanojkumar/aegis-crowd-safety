"""Live analytics snapshot, /api/v1/debug/pipeline, and WebSocket telemetry push (/ws/live)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from . import db as db_mod
from .models import AdminAccount
from .rbac import assert_venue_access, get_effective_permissions, resolve_scoped_camera_ids
from .routes_auth import ADMIN_DIAGNOSTIC_ROLES, get_current_admin, require_diagnostic_admin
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
    venue_id: str | None = Query(default=None),
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(db_mod.get_db),
) -> dict:
    eff_venue = venue_id or (None if getattr(admin, "role", "") == "super_admin" else getattr(admin, "venue_id", None))
    cam_ids = resolve_scoped_camera_ids(db, admin, eff_venue)
    return get_live_telemetry(db, camera_ids=cam_ids)


@router.get("/api/v1/debug/pipeline")
def debug_pipeline(
    admin: AdminAccount = Depends(require_diagnostic_admin),
    db: Session = Depends(db_mod.get_db),
) -> dict:
    """Authenticated administrator diagnostic endpoint for /debug."""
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
            try:
                live_tok = decode_token(token, "access")
            except Exception:
                await websocket.close(code=1008)
                return
            db = db_mod.SessionLocal()
            try:
                fresh_admin = db.query(AdminAccount).filter(AdminAccount.username == live_tok.get("sub")).first()
                if not fresh_admin or not getattr(fresh_admin, "is_active", True):
                    await websocket.close(code=1008)
                    return
                if eff_venue:
                    assert_venue_access(db, fresh_admin, eff_venue)
                cam_ids = resolve_scoped_camera_ids(db, fresh_admin, eff_venue)
                payload = get_live_telemetry(db, camera_ids=cam_ids)
            except Exception:
                await websocket.close(code=1008)
                return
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
async def websocket_debug(
    websocket: WebSocket,
    token: str = Query(default=""),
) -> None:
    """Authenticated diagnostic WebSocket for /debug page."""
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
        if (
            not admin
            or not getattr(admin, "is_active", True)
            or getattr(admin, "role", "operator") not in ADMIN_DIAGNOSTIC_ROLES
            or "system.health.read" not in get_effective_permissions(db, admin)
        ):
            await websocket.close(code=1008)
            return
    finally:
        db.close()

    await websocket.accept()
    record_ws_client(1)
    try:
        while True:
            try:
                dbg_tok = decode_token(token, "access")
            except Exception:
                await websocket.close(code=1008)
                return
            db = db_mod.SessionLocal()
            try:
                fresh_admin = db.query(AdminAccount).filter(AdminAccount.username == dbg_tok.get("sub")).first()
                if (
                    not fresh_admin
                    or not getattr(fresh_admin, "is_active", True)
                    or getattr(fresh_admin, "role", "operator") not in ADMIN_DIAGNOSTIC_ROLES
                    or "system.health.read" not in get_effective_permissions(db, fresh_admin)
                ):
                    await websocket.close(code=1008)
                    return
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
