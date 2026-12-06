"""Phone browser camera pairing, WebSocket JPEG ingest, telemetry, and diagnostics."""
from __future__ import annotations

import asyncio
import hashlib
import io
import secrets
from datetime import datetime, timedelta, timezone

import qrcode
import qrcode.image.svg
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query, Request, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from . import db as db_mod
from .audit import record_audit
from .config import get_settings
from .db import get_db
from .models import AdminAccount, Camera, CameraGroup, MobilePairing
from .rbac import assert_camera_access, require_permission
from .routes_auth import get_current_admin
from .security import create_token, decode_token
from .vision_bridge import get_pairing_diagnostics, start_mobile_worker, stop_camera_worker, update_pairing_diag

router = APIRouter(tags=["mobile"])


class PairRequestBody(BaseModel):
    public_base_url: str | None = Field(default=None, max_length=256)


class MobileConnectBody(BaseModel):
    device_name: str = Field(default="Phone Camera", min_length=1, max_length=80)


class MobileTelemetryBody(BaseModel):
    lat: float | None = None
    lng: float | None = None
    battery_pct: int | None = Field(default=None, ge=0, le=100)
    facing_mode: str | None = None


class MobileDiagBody(BaseModel):
    permissions_granted: bool = False
    error: str = ""


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _make_qr_svg(url: str) -> str:
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


@router.post("/api/v1/mobile/pair", status_code=status.HTTP_201_CREATED)
def create_mobile_pair(
    request: Request,
    body: PairRequestBody | None = Body(default=None),
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    raw_token = f"pair_{secrets.token_urlsafe(24)}"
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=120)
    pairing = MobilePairing(token_hash=_hash_token(raw_token), expires_at=expires_at)
    db.add(pairing)
    db.commit()

    base_url = (body.public_base_url.strip().rstrip("/") if body and body.public_base_url else "") or get_settings().effective_public_base_url
    connect_url = f"{base_url}/connect?token={raw_token}"
    qr_svg = _make_qr_svg(connect_url)

    update_pairing_diag(
        token_created=True,
        qr_url=connect_url,
        phone_page_opened=False,
        permissions_granted=False,
        first_frame_received=False,
        gps_received=False,
        last_error="" if "localhost" not in connect_url and "127.0.0.1" not in connect_url else "QR URL points to localhost; set PUBLIC_BASE_URL or start a Cloudflare tunnel.",
    )
    record_audit(db, actor=admin.username, action="mobile.pair_created", target_type="mobile_pairing", target_id=pairing.id, ip_address=request.client.host if request.client else "")
    return {
        "pair_token": raw_token,
        "connect_url": connect_url,
        "public_base_url": base_url,
        "qr_svg": qr_svg,
        "expires_at": expires_at.isoformat(),
        "ttl_seconds": 120,
    }


@router.get("/api/v1/mobile/pair-status")
def mobile_pair_page_opened(token: str = Query(default=""), db: Session = Depends(get_db)) -> dict:
    """Called by /connect page on load to record phone_page_opened in pairing diagnostics."""
    if not token:
        update_pairing_diag(last_error="Phone opened /connect without a token")
        raise HTTPException(status_code=400, detail="Missing token")
    pairing = db.query(MobilePairing).filter(MobilePairing.token_hash == _hash_token(token)).first()
    if not pairing:
        update_pairing_diag(phone_page_opened=True, last_error="Invalid pairing token")
        raise HTTPException(status_code=404, detail="Invalid pairing token")
    exp = pairing.expires_at if pairing.expires_at.tzinfo else pairing.expires_at.replace(tzinfo=timezone.utc)
    if pairing.used or pairing.revoked or datetime.now(timezone.utc) > exp:
        update_pairing_diag(phone_page_opened=True, last_error="Pairing token expired or already used")
        raise HTTPException(status_code=401, detail="Pairing token expired or already used")
    update_pairing_diag(phone_page_opened=True, last_error="")
    return {"valid": True, "expires_at": pairing.expires_at.isoformat()}


@router.post("/api/v1/mobile/connect")
def connect_mobile_phone(
    body: MobileConnectBody,
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
) -> dict:
    if not authorization.startswith("Pair "):
        raise HTTPException(status_code=401, detail="Missing Pair token")
    raw_token = authorization.removeprefix("Pair ").strip()
    pairing = db.query(MobilePairing).filter(MobilePairing.token_hash == _hash_token(raw_token)).first()
    if not pairing or pairing.used or pairing.revoked:
        update_pairing_diag(last_error="Pairing token is invalid or already used")
        raise HTTPException(status_code=401, detail="Pairing token is invalid or already used")
    exp = pairing.expires_at if pairing.expires_at.tzinfo else pairing.expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        update_pairing_diag(last_error="Pairing token expired")
        raise HTTPException(status_code=401, detail="Pairing token expired")

    cam = Camera(
        name=body.device_name.strip(),
        source_type="mobile",
        source_uri_enc="",
        mount_type="situational_view",
        floor_label="Mobile",
        status="online",
        last_seen_at=datetime.now(timezone.utc),
    )
    db.add(cam)
    db.flush()

    pairing.used = True
    pairing.camera_id = cam.id
    db.commit()
    db.refresh(cam)

    start_mobile_worker(cam.id, db=db)
    ingest_token = create_token(cam.id, "mobile_ingest", ttl_sec=12 * 3600)
    update_pairing_diag(phone_page_opened=True, permissions_granted=True, last_error="")
    return {
        "camera_id": cam.id,
        "camera_name": cam.name,
        "mount_type": cam.mount_type,
        "ingest_token": ingest_token,
    }


def _verify_mobile_ingest(camera_id: str, bearer: str, db: Session) -> Camera:
    payload = decode_token(bearer, "mobile_ingest")
    if payload.get("sub") != camera_id:
        raise HTTPException(status_code=403, detail="Token does not match camera")
    pairing = db.query(MobilePairing).filter(MobilePairing.camera_id == camera_id).first()
    if pairing and pairing.revoked:
        raise HTTPException(status_code=401, detail="Mobile camera access revoked")
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam or cam.status == "revoked":
        raise HTTPException(status_code=401, detail="Mobile camera not active")
    return cam


@router.post("/api/v1/mobile/{camera_id}/diagnostics")
def mobile_report_diagnostics(
    camera_id: str,
    body: MobileDiagBody,
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
) -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing mobile ingest token")
    _verify_mobile_ingest(camera_id, authorization.removeprefix("Bearer ").strip(), db)
    update_pairing_diag(permissions_granted=body.permissions_granted, last_error=body.error)
    return {"ok": True}


@router.post("/api/v1/mobile/{camera_id}/telemetry")
def mobile_telemetry(
    camera_id: str,
    body: MobileTelemetryBody,
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
) -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing mobile ingest token")
    cam = _verify_mobile_ingest(camera_id, authorization.removeprefix("Bearer ").strip(), db)
    if body.lat is not None:
        cam.gps_lat = body.lat
    if body.lng is not None:
        cam.gps_lng = body.lng
    if body.lat is not None and body.lng is not None:
        update_pairing_diag(gps_received=True)
    cam.last_seen_at = datetime.now(timezone.utc)
    cam.status = "online"
    db.commit()
    return {"ok": True}


@router.post("/api/v1/mobile/{camera_id}/frame")
async def mobile_frame_ingest(
    camera_id: str,
    request: Request,
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
) -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing mobile ingest token")
    cam = _verify_mobile_ingest(camera_id, authorization.removeprefix("Bearer ").strip(), db)
    raw = await request.body()
    if not raw or len(raw) > 2 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Frame must be between 1B and 2MB")
    worker = start_mobile_worker(cam.id, db=db)
    if worker._infer_lock.locked():
        worker.record_stale_drop()
        return {"ok": True, "dropped_stale": True, "tracks_count": worker.metrics.tracks_count}
    try:
        await asyncio.to_thread(worker.push_jpeg, raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    update_pairing_diag(first_frame_received=True, last_error="")
    cam.last_seen_at = datetime.now(timezone.utc)
    cam.fps = worker.metrics.fps
    cam.latency_ms = worker.metrics.inference_ms
    cam.status = "online"
    db.commit()
    return {"ok": True, "tracks_count": worker.metrics.tracks_count}


@router.websocket("/ws/mobile/{camera_id}/ingest")
async def websocket_mobile_ingest(websocket: WebSocket, camera_id: str, token: str = Query(default="")) -> None:
    """WebSocket + binary JPEG frame ingest at 8-10 FPS for paired phone cameras."""
    if not token:
        await websocket.close(code=1008)
        return
    db = db_mod.SessionLocal()
    try:
        cam = _verify_mobile_ingest(camera_id, token, db)
        worker = start_mobile_worker(cam.id, db=db)
    except Exception:
        db.close()
        await websocket.close(code=1008)
        return
    db.close()

    await websocket.accept()
    try:
        while True:
            raw = await websocket.receive_bytes()
            if not raw or len(raw) > 2 * 1024 * 1024:
                continue
            if worker._infer_lock.locked():
                worker.record_stale_drop()
                continue
            try:
                await asyncio.to_thread(worker.push_jpeg, raw)
                update_pairing_diag(first_frame_received=True, last_error="")
                await websocket.send_json({"ok": True, "tracks_count": worker.metrics.tracks_count, "fps": worker.metrics.fps})
            except ValueError as exc:
                update_pairing_diag(last_error=str(exc))
    except WebSocketDisconnect:
        return


@router.post("/api/v1/mobile/{camera_id}/disconnect")
def mobile_disconnect(
    camera_id: str,
    authorization: str = Header(default=""),
    db: Session = Depends(get_db),
) -> dict:
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing mobile ingest token")
    cam = _verify_mobile_ingest(camera_id, authorization.removeprefix("Bearer ").strip(), db)
    stop_camera_worker(cam.id)
    cam.status = "offline"
    db.commit()
    return {"status": "offline"}


@router.post("/api/v1/mobile/{camera_id}/revoke")
def admin_revoke_mobile(
    camera_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    assert_camera_access(db, admin, cam.id)
    venue_id = None
    if cam.group_id:
        grp = db.query(CameraGroup).filter(CameraGroup.id == cam.group_id).first()
        venue_id = grp.venue_id if grp else None
    require_permission(db, admin, "cameras.manage", venue_id=venue_id)
    stop_camera_worker(cam.id)
    cam.status = "revoked"
    db.query(MobilePairing).filter(MobilePairing.camera_id == camera_id).update({"revoked": True})
    db.commit()
    record_audit(db, actor=admin.username, action="mobile.revoked", target_type="camera", target_id=camera_id, ip_address=request.client.host if request.client else "")
    return {"status": "revoked"}
