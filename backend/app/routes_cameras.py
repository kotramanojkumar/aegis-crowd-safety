"""Camera CRUD, video file upload, connection test, and authenticated MJPEG streaming."""
from __future__ import annotations

import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from vision.pipeline import probe_usb_devices, test_source_connection

from .audit import record_audit
from .config import get_settings
from .db import get_db
from .models import AdminAccount, Camera
from .routes_auth import get_current_admin
from .security import decode_token, decrypt_secret, encrypt_secret
from .vision_bridge import get_worker, mjpeg_frames, start_camera_worker, stop_camera_worker

router = APIRouter(prefix="/api/v1/cameras", tags=["cameras"])

ALLOWED_VIDEO_EXTS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
ALLOWED_PHOTO_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ALLOWED_UPLOAD_EXTS = ALLOWED_VIDEO_EXTS | ALLOWED_PHOTO_EXTS
MAX_UPLOAD_BYTES = 3 * 1024 * 1024 * 1024  # 3 GB
MAX_VIDEO_DURATION_SEC = 4 * 60 * 60       # 4 hours
CREDENTIAL_RE = re.compile(r"://[^/@]+:[^/@]+@")


class CameraCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    source_type: str = Field(pattern="^(rtsp|http|onvif|webcam|file|mobile)$")
    source_uri: str = Field(default="", max_length=512)
    mount_type: str = Field(default="fixed", pattern="^(fixed|situational_view)$")
    floor_label: str = Field(default="Ground Floor", max_length=64)
    group_id: str | None = None
    map_position: dict = Field(default_factory=lambda: {"x": 0.5, "y": 0.5})


class CameraUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    mount_type: str | None = Field(default=None, pattern="^(fixed|situational_view)$")
    floor_label: str | None = Field(default=None, max_length=64)
    group_id: str | None = None
    map_position: dict | None = None


def _redact_uri(uri: str) -> str:
    if not uri or "://" not in uri:
        return uri
    parts = urlsplit(uri)
    if parts.username or parts.password:
        host = parts.hostname or ""
        port = f":{parts.port}" if parts.port else ""
        return urlunsplit((parts.scheme, f"***:***@{host}{port}", parts.path, parts.query, ""))
    return uri


def _encode_uri(uri: str) -> str:
    if not uri:
        return ""
    if get_settings().encryption_key:
        return "enc:" + encrypt_secret(uri)
    if CREDENTIAL_RE.search(uri):
        raise HTTPException(
            status_code=400,
            detail="CS_ENCRYPTION_KEY must be configured before saving credential-bearing RTSP URLs.",
        )
    return "plain:" + uri


def _decode_uri(stored: str) -> str:
    if not stored:
        return ""
    if stored.startswith("enc:"):
        return decrypt_secret(stored[4:])
    if stored.startswith("plain:"):
        return stored[6:]
    return stored


def _serialize_camera(cam: Camera) -> dict:
    worker = get_worker(cam.id)
    raw_uri = _decode_uri(cam.source_uri_enc) if cam.source_uri_enc else ""
    return {
        "id": cam.id,
        "group_id": cam.group_id,
        "name": cam.name,
        "source_type": cam.source_type,
        "source_uri_redacted": _redact_uri(raw_uri),
        "mount_type": cam.mount_type,
        "floor_label": cam.floor_label,
        "map_position": cam.map_position,
        "gps_lat": cam.gps_lat,
        "gps_lng": cam.gps_lng,
        "status": worker.metrics.status if worker else cam.status,
        "last_error": worker.metrics.last_error if worker else "",
        "fps": worker.metrics.fps if worker else cam.fps,
        "latency_ms": worker.metrics.inference_ms if worker else cam.latency_ms,
        "tracks_count": worker.metrics.tracks_count if worker else 0,
        "last_seen_at": cam.last_seen_at.isoformat() if cam.last_seen_at else None,
        "created_at": cam.created_at.isoformat() if cam.created_at else None,
    }


@router.get("/devices")
def list_usb_devices(
    admin: AdminAccount = Depends(get_current_admin),
) -> dict:
    """Probe local video device indices 0-9 (DSHOW -> MSMF -> default on Windows)."""
    devices = probe_usb_devices(9)
    return {"items": devices}


@router.get("")
def list_cameras(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cams = db.query(Camera).order_by(Camera.created_at.desc()).all()
    return {"items": [_serialize_camera(c) for c in cams]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_camera(
    body: CameraCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam = Camera(
        name=body.name.strip(),
        source_type=body.source_type,
        source_uri_enc=_encode_uri(body.source_uri.strip()),
        mount_type="situational_view" if body.source_type == "mobile" else body.mount_type,
        floor_label=body.floor_label.strip(),
        group_id=body.group_id,
        map_position=body.map_position,
        status="offline",
    )
    db.add(cam)
    db.commit()
    db.refresh(cam)

    if not os.getenv("PYTEST_CURRENT_TEST") and cam.source_type != "mobile":
        raw_uri = body.source_uri.strip()
        ok, info = test_source_connection(cam.source_type, raw_uri)
        if ok:
            cam.status = "online"
            cam.latency_ms = float(info.get("latency_ms", 0.0))
            cam.last_seen_at = datetime.now(timezone.utc)
            db.commit()
        start_camera_worker(cam.id, cam.source_type, raw_uri, db=db)

    client_ip = request.client.host if request.client else ""
    record_audit(
        db,
        actor=admin.username,
        action="camera.created",
        target_type="camera",
        target_id=cam.id,
        details={"name": cam.name, "source_type": cam.source_type},
        ip_address=client_ip,
    )
    return _serialize_camera(cam)


@router.patch("/{camera_id}")
def update_camera(
    camera_id: str,
    body: CameraUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    for field in ("name", "mount_type", "floor_label", "group_id", "map_position"):
        val = getattr(body, field)
        if val is not None or field == "group_id":
            if field in body.model_fields_set:
                setattr(cam, field, val)
    db.commit()
    db.refresh(cam)
    client_ip = request.client.host if request.client else ""
    record_audit(
        db,
        actor=admin.username,
        action="camera.updated",
        target_type="camera",
        target_id=cam.id,
        details=body.model_dump(exclude_none=True),
        ip_address=client_ip,
    )
    return _serialize_camera(cam)


@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_camera(
    camera_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> None:
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    stop_camera_worker(camera_id)
    db.delete(cam)
    db.commit()
    client_ip = request.client.host if request.client else ""
    record_audit(
        db,
        actor=admin.username,
        action="camera.deleted",
        target_type="camera",
        target_id=camera_id,
        ip_address=client_ip,
    )


@router.post("/upload")
def upload_video_file(
    request: Request,
    file: UploadFile = File(...),
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    ext = Path(file.filename or "").suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file format. Allowed: {', '.join(sorted(ALLOWED_UPLOAD_EXTS))}",
        )
    upload_dir = Path(get_settings().media_dir) / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    target = upload_dir / f"{uuid.uuid4().hex}{ext}"

    total_bytes = 0
    chunk_size = 1024 * 1024
    try:
        with target.open("wb") as out:
            while True:
                chunk = file.file.read(chunk_size)
                if not chunk:
                    break
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Uploaded file exceeds 3 GB limit")
                out.write(chunk)
    except HTTPException:
        target.unlink(missing_ok=True)
        raise

    media_type = "photo" if ext in ALLOWED_PHOTO_EXTS else "video"
    duration_sec: float | None = None
    if media_type == "video":
        import cv2

        cap = cv2.VideoCapture(str(target))
        try:
            if cap.isOpened():
                fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
                frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
                if fps > 0 and frame_count > 0:
                    duration_sec = round(frame_count / fps, 2)
                    if duration_sec > MAX_VIDEO_DURATION_SEC:
                        target.unlink(missing_ok=True)
                        raise HTTPException(status_code=400, detail="Video length exceeds 4-hour limit")
        finally:
            cap.release()

    client_ip = request.client.host if request.client else ""
    record_audit(
        db,
        actor=admin.username,
        action=f"camera.{media_type}_uploaded",
        target_type="file",
        target_id=target.name,
        ip_address=client_ip,
    )
    return {
        "path": str(target),
        "filename": file.filename,
        "media_type": media_type,
        "size_bytes": total_bytes,
        "duration_seconds": duration_sec,
    }


@router.post("/{camera_id}/test")
def test_and_start_camera(
    camera_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")
    uri = _decode_uri(cam.source_uri_enc)
    if cam.source_type == "mobile":
        return {"ok": True, "status": cam.status, "message": "Mobile cameras connect via QR pairing."}

    # Avoid opening a second VideoCapture on a USB webcam index that is already streaming
    existing_worker = get_worker(cam.id)
    if cam.source_type == "webcam" and existing_worker is not None and existing_worker.metrics.status == "online":
        return {
            "ok": True,
            "camera": _serialize_camera(cam),
            "probe": {"width": 640, "height": 480, "latency_ms": existing_worker.metrics.inference_ms, "backend": "active"},
        }

    ok, info = test_source_connection(cam.source_type, uri)
    if not ok:
        cam.status = "offline"
        db.commit()
        raise HTTPException(status_code=422, detail=info.get("error", "Camera connection test failed"))

    cam.status = "online"
    cam.latency_ms = float(info.get("latency_ms", 0.0))
    cam.last_seen_at = datetime.now(timezone.utc)
    db.commit()
    start_camera_worker(cam.id, cam.source_type, uri, db=db)
    client_ip = request.client.host if request.client else ""
    record_audit(
        db,
        actor=admin.username,
        action="camera.tested",
        target_type="camera",
        target_id=cam.id,
        details=info,
        ip_address=client_ip,
    )
    return {"ok": True, "camera": _serialize_camera(cam), "probe": info}


@router.get("/{camera_id}/stream")
def stream_camera(
    camera_id: str,
    boxes: bool = Query(default=True),
    blur_faces: bool = Query(default=False),
    token: str | None = Query(default=None),
    request: Request = None,
    db: Session = Depends(get_db),
):
    auth_header = request.headers.get("Authorization", "") if request else ""
    bearer = auth_header.removeprefix("Bearer ").strip() if auth_header.startswith("Bearer ") else token
    if not bearer:
        raise HTTPException(status_code=401, detail="Authentication required for stream")
    payload = decode_token(bearer, "access")
    admin = db.query(AdminAccount).filter(AdminAccount.username == payload["sub"]).first()
    if not admin:
        raise HTTPException(status_code=401, detail="Admin account not found")

    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        raise HTTPException(status_code=404, detail="Camera not found")

    worker = get_worker(camera_id)
    if worker is None:
        uri = _decode_uri(cam.source_uri_enc)
        worker = start_camera_worker(cam.id, cam.source_type, uri, db=db)

    return StreamingResponse(
        mjpeg_frames(worker, show_boxes=boxes, blur_faces=blur_faces),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )
