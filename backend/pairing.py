"""Phone camera QR pairing and RAM-only frame ingestion for Aegis Crowd Safety."""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import secrets
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import cv2
import numpy as np
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import decode_access_token, require_roles
from backend.config import get_settings
from backend.contracts import Role, UserClaims
from backend.database import EntityNotFoundError, InMemoryAegisRepository, get_repository
from backend.ws import DashboardWebSocketManager, get_ws_manager

DEFAULT_PAIRING_TTL_SECONDS = 300
DEFAULT_CAMERA_SESSION_TTL_SECONDS = 3600
MAX_FRAME_WIDTH_PX = 640
MAX_FRAME_BYTES = 10 * 1024 * 1024  # 10 MiB RAM cap
GPS_SCOPE_NOTE = "GPS is camera/site location only; never individual tracking."

_camera_bearer_scheme = HTTPBearer(auto_error=False)


class PairingTokenInvalidError(ValueError):
    """Raised when a pairing token is unknown or malformed."""


class PairingTokenReplayError(ValueError):
    """Raised when a one-use pairing token has already been redeemed."""


class PairingTokenExpiredError(ValueError):
    """Raised when a pairing token has exceeded its TTL."""


class CameraSessionError(ValueError):
    """Raised when a camera session bearer token is missing, invalid, or expired."""


class CameraSessionForbiddenError(ValueError):
    """Raised when a camera session token does not match the target camera_id."""


def _sha256_hex(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    return now.replace(tzinfo=timezone.utc) if now.tzinfo is None else now.astimezone(timezone.utc)


@dataclass
class _PairingRecord:
    """In-memory pairing token metadata; only the SHA-256 hash is stored."""

    token_hash: str
    camera_id: str
    created_at: datetime
    expires_at: datetime
    used: bool = False
    redeemed_at: datetime | None = None


@dataclass
class _CameraSessionRecord:
    """In-memory redeemed camera session; only the SHA-256 hash is stored."""

    session_hash: str
    camera_id: str
    created_at: datetime
    expires_at: datetime


class PairingTokenStore:
    """Thread-safe, in-memory store for one-use QR pairing tokens and camera sessions."""

    def __init__(
        self,
        *,
        ttl_seconds: int = DEFAULT_PAIRING_TTL_SECONDS,
        session_ttl_seconds: int = DEFAULT_CAMERA_SESSION_TTL_SECONDS,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive.")
        if session_ttl_seconds <= 0:
            raise ValueError("session_ttl_seconds must be positive.")
        self.ttl_seconds = ttl_seconds
        self.session_ttl_seconds = session_ttl_seconds
        self._lock = threading.Lock()
        self._tokens: dict[str, _PairingRecord] = {}
        self._sessions: dict[str, _CameraSessionRecord] = {}

    def issue_token(
        self,
        *,
        camera_id: str | None = None,
        now: datetime | None = None,
    ) -> tuple[str, str, int]:
        """Generate a 256-bit random pairing token and store only its SHA-256 hash."""
        ref_now = _utc_now(now)
        cam_id = camera_id.strip() if camera_id and camera_id.strip() else f"cam-{uuid.uuid4().hex[:12]}"
        raw_token = secrets.token_urlsafe(32)
        token_hash = _sha256_hex(raw_token)
        record = _PairingRecord(
            token_hash=token_hash,
            camera_id=cam_id,
            created_at=ref_now,
            expires_at=ref_now + timedelta(seconds=self.ttl_seconds),
        )
        with self._lock:
            self._prune_expired_unlocked(ref_now)
            self._tokens[token_hash] = record
        return cam_id, raw_token, self.ttl_seconds

    def _prune_expired_unlocked(self, ref_now: datetime) -> int:
        """Remove expired pairing tokens and camera sessions; caller must hold _lock."""
        expired_tokens = [
            k for k, rec in self._tokens.items() if ref_now >= rec.expires_at
        ]
        for k in expired_tokens:
            del self._tokens[k]
        expired_sessions = [
            k for k, sess in self._sessions.items() if ref_now >= sess.expires_at
        ]
        for k in expired_sessions:
            del self._sessions[k]
        return len(expired_tokens) + len(expired_sessions)

    def prune_expired(self, *, now: datetime | None = None) -> int:
        """Prune expired pairing tokens and camera sessions from RAM."""
        ref_now = _utc_now(now)
        with self._lock:
            return self._prune_expired_unlocked(ref_now)

    def redeem(
        self,
        raw_token: str,
        *,
        now: datetime | None = None,
    ) -> tuple[str, str, int]:
        """Atomically validate and consume a one-use pairing token, issuing a camera session."""
        if not raw_token:
            raise PairingTokenInvalidError("Pairing token is required.")
        ref_now = _utc_now(now)
        token_hash = _sha256_hex(raw_token)

        with self._lock:
            record = self._tokens.get(token_hash)
            if record is None:
                raise PairingTokenInvalidError("Unknown pairing token.")
            if record.used:
                raise PairingTokenReplayError("Pairing token has already been redeemed.")
            if ref_now >= record.expires_at:
                raise PairingTokenExpiredError("Pairing token has expired.")

            record.used = True
            record.redeemed_at = ref_now

            camera_token = secrets.token_urlsafe(32)
            session_hash = _sha256_hex(camera_token)
            self._sessions[session_hash] = _CameraSessionRecord(
                session_hash=session_hash,
                camera_id=record.camera_id,
                created_at=ref_now,
                expires_at=ref_now + timedelta(seconds=self.session_ttl_seconds),
            )
            return record.camera_id, camera_token, self.session_ttl_seconds

    def verify_camera_session(
        self,
        raw_session_token: str,
        camera_id: str,
        *,
        now: datetime | None = None,
    ) -> None:
        """Validate a redeemed camera session token against the target camera_id."""
        if not raw_session_token:
            raise CameraSessionError("Missing camera session token.")
        ref_now = _utc_now(now)
        session_hash = _sha256_hex(raw_session_token)

        with self._lock:
            session = self._sessions.get(session_hash)
            if session is None:
                raise CameraSessionError("Invalid camera session token.")
            if ref_now >= session.expires_at:
                del self._sessions[session_hash]
                raise CameraSessionError("Camera session token has expired.")
            if session.camera_id != camera_id:
                raise CameraSessionForbiddenError(
                    "Camera session token is not authorized for this camera_id."
                )

    def clear(self) -> None:
        """Clear all stored pairing tokens and camera sessions (for testing)."""
        with self._lock:
            self._tokens.clear()
            self._sessions.clear()


_DEFAULT_STORE = PairingTokenStore()


def get_pairing_store() -> PairingTokenStore:
    """Return the process-wide Phase 2 PairingTokenStore."""
    return _DEFAULT_STORE


class PairQRRequest(BaseModel):
    """Optional parameters for generating a phone-camera pairing QR token."""

    model_config = ConfigDict(extra="forbid")

    camera_id: str | None = Field(default=None, min_length=1)
    lan_ip: str | None = Field(default=None, min_length=1)
    port: int | None = Field(default=None, ge=1, le=65535)


class PairQRResponse(BaseModel):
    """QR pairing token response returned to an authorized operator."""

    camera_id: str
    token: str
    expires_in_seconds: int
    pairing_url: str


class PairRedeemResponse(BaseModel):
    """One-use pairing redemption response containing upload endpoint and camera bearer."""

    camera_id: str
    upload_endpoint: str
    camera_token: str
    token_type: str = "bearer"
    expires_in_seconds: int


class PhoneFrameResponse(BaseModel):
    """Metadata summary for a RAM-processed phone JPEG frame (never persisted)."""

    status: str = "accepted"
    camera_id: str
    width: int
    height: int
    person_count: int = 0
    lat: float | None = None
    lon: float | None = None
    gps_consent: bool
    gps_scope_note: str = GPS_SCOPE_NOTE
    persisted: bool = False


def _resolve_lan_endpoint(
    request: Request,
    payload: PairQRRequest | None,
) -> tuple[str, int]:
    lan_ip = (
        payload.lan_ip
        if payload and payload.lan_ip
        else os.getenv("AEGIS_LAN_IP", request.url.hostname or "127.0.0.1")
    ).strip()
    if not lan_ip or any(c in lan_ip for c in ("/", "?", "#", "@", " ", "\t", "\r", "\n")):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid pairing host.",
        )
    settings = get_settings()
    if settings.allowed_pairing_hosts and lan_ip not in settings.allowed_pairing_hosts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Pairing host is not in AEGIS_ALLOWED_PAIRING_HOSTS.",
        )
    if payload and payload.port is not None:
        port = payload.port
    else:
        env_port = os.getenv("AEGIS_PORT")
        port = int(env_port) if env_port else (request.url.port or 8000)
    return lan_ip, port


def _parse_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off", ""}:
            return False
    return bool(value)


def _parse_optional_float(value: Any, name: str, low: float, high: float) -> float | None:
    if value is None or value == "":
        return None
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid {name} coordinate.",
        ) from exc
    if not (low <= parsed <= high):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"{name} must be between {low} and {high}.",
        )
    return parsed


_LATEST_RAM_FRAMES: dict[str, bytes] = {}
_LATEST_RAM_COUNTS: dict[str, int] = {}
_FRAME_LOCK = threading.Lock()
_YOLOX_LOCK = threading.Lock()
_YOLOX_DETECTOR: Any = None
_CAMERA_TRACKERS: dict[str, Any] = {}
_CAMERA_COUNTERS: dict[str, Any] = {}


def _get_yolox_detector() -> Any:
    """Lazily load the YOLOX-Nano ONNX person detector once per process."""
    global _YOLOX_DETECTOR
    if _YOLOX_DETECTOR is not None:
        return _YOLOX_DETECTOR
    with _YOLOX_LOCK:
        if _YOLOX_DETECTOR is None:
            from pathlib import Path
            from edge.detection.yolox_onnx import YOLOXNanoDetector

            model_path = Path(__file__).resolve().parent.parent / "models" / "yolox_nano.onnx"
            if model_path.is_file():
                _YOLOX_DETECTOR = YOLOXNanoDetector(model_path, conf_threshold=0.30, nms_threshold=0.45)
        return _YOLOX_DETECTOR


def _decode_resize_and_count_in_ram(
    raw_bytes: bytes,
    camera_id: str = "default",
) -> tuple[int, int, int, bytes]:
    """Decode JPEG bytes strictly in RAM, downscale width <= 640px, and run YOLOX-Nano + ByteTrack."""
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Empty image payload.",
        )
    if len(raw_bytes) > MAX_FRAME_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="Frame exceeds maximum allowed size.",
        )

    buf = np.frombuffer(raw_bytes, dtype=np.uint8)
    frame = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    if frame is None or frame.size == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid JPEG frame bytes.",
        )

    height, width = frame.shape[:2]
    if width > MAX_FRAME_WIDTH_PX:
        scale = MAX_FRAME_WIDTH_PX / float(width)
        new_height = max(1, int(round(height * scale)))
        frame = cv2.resize(frame, (MAX_FRAME_WIDTH_PX, new_height), interpolation=cv2.INTER_AREA)
        height, width = frame.shape[:2]

    person_count = 0
    annotated = frame
    try:
        detector = _get_yolox_detector()
        if detector is not None:
            import time as _time
            from edge.camera_adapters.base import FramePacket
            from edge.tracking.bytetrack import ByteTracker, TripwireCounter

            pkt = FramePacket(
                camera_id=camera_id,
                source_type="PHONE",
                is_simulated=False,
                timestamp_ns=_time.time_ns(),
                width=int(width),
                height=int(height),
                frame_data=frame.tobytes(),
            )
            det_batch = detector.detect(pkt)
            with _YOLOX_LOCK:
                tracker = _CAMERA_TRACKERS.get(camera_id)
                if tracker is None:
                    tracker = ByteTracker(track_thresh=0.30, match_thresh=0.25, max_time_lost=15)
                    _CAMERA_TRACKERS[camera_id] = tracker
                counter = _CAMERA_COUNTERS.get(camera_id)
                if counter is None:
                    mid_y = float(height) * 0.55
                    counter = TripwireCounter(p1=(0.0, mid_y), p2=(float(width), mid_y))
                    _CAMERA_COUNTERS[camera_id] = counter

                track_batch = tracker.update(det_batch)
                _ = counter.update(track_batch)

            person_count = len(track_batch.tracks)
            annotated = frame.copy()
            mid_y_px = int(round(height * 0.55))
            cv2.line(annotated, (0, mid_y_px), (width, mid_y_px), (245, 158, 11), 1)
            for trk in track_batch.tracks:
                d = trk.detection
                x1, y1, x2, y2 = int(d.x1), int(d.y1), int(d.x2), int(d.y2)
                cv2.rectangle(annotated, (x1, y1), (x2, y2), (56, 189, 248), 2)
                label = f"ID:{trk.track_id} {int(d.confidence * 100)}%"
                cv2.putText(
                    annotated,
                    label,
                    (x1, max(14, y1 - 6)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.45,
                    (56, 189, 248),
                    1,
                    cv2.LINE_AA,
                )
    except Exception:
        person_count = 0

    ok, enc = cv2.imencode(".jpg", annotated, [int(cv2.IMWRITE_JPEG_QUALITY), 78])
    out_bytes = enc.tobytes() if ok else raw_bytes
    # Frame array stays strictly in RAM and is never written to disk or DB.
    return int(width), int(height), person_count, out_bytes


def _decode_and_resize_in_ram(raw_bytes: bytes) -> tuple[int, int]:
    """Decode JPEG bytes strictly in RAM via OpenCV and downscale width to <= 640px."""
    width, height, _, _ = _decode_resize_and_count_in_ram(raw_bytes)
    return width, height


def _check_content_length(request: Request, max_allowed_bytes: int) -> None:
    """Reject oversized requests early via Content-Length before buffering."""
    raw_len = request.headers.get("content-length")
    if raw_len is not None:
        try:
            content_len = int(raw_len)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid Content-Length header.",
            ) from exc
        if content_len > max_allowed_bytes:
            raise HTTPException(
                status_code=413,
                detail="Frame exceeds maximum allowed size.",
            )


async def _read_stream_bounded(request: Request, max_allowed_bytes: int) -> bytes:
    """Stream request body chunks with an incremental byte-count abort."""
    _check_content_length(request, max_allowed_bytes)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        if not chunk:
            continue
        total += len(chunk)
        if total > max_allowed_bytes:
            raise HTTPException(
                status_code=413,
                detail="Frame exceeds maximum allowed size.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def _read_upload_bounded(upload: Any, max_allowed_bytes: int) -> bytes:
    """Read multipart UploadFile in bounded chunks, aborting before exceeding max_allowed_bytes."""
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await upload.read(65536)
        if not chunk:
            break
        total += len(chunk)
        if total > max_allowed_bytes:
            raise HTTPException(
                status_code=413,
                detail="Frame exceeds maximum allowed size.",
            )
        chunks.append(chunk)
    return b"".join(chunks)


async def _extract_frame_and_gps(
    request: Request,
) -> tuple[bytes, float | None, float | None, bool]:
    """Extract frame bytes and GPS fields using bounded streaming reads."""
    content_type = (request.headers.get("content-type") or "").lower()

    if "application/json" in content_type:
        import json

        max_json_bytes = int(MAX_FRAME_BYTES * 1.4) + 65536
        raw_json = await _read_stream_bounded(request, max_json_bytes)
        try:
            body = json.loads(raw_json.decode("utf-8"))
        except Exception as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Malformed JSON body.",
            ) from exc
        if not isinstance(body, dict):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="JSON body must be an object.",
            )
        b64_payload = body.get("frame_b64") or body.get("image_b64") or body.get("frame")
        if not isinstance(b64_payload, str) or not b64_payload.strip():
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Base64 frame field (frame_b64/image_b64/frame) is required.",
            )
        if "," in b64_payload and b64_payload.lstrip().startswith("data:"):
            b64_payload = b64_payload.split(",", 1)[1]
        try:
            raw_bytes = base64.b64decode(b64_payload, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid base64 frame encoding.",
            ) from exc
        gps_consent = _parse_bool(body.get("gps_consent"), default=False)
        lat = _parse_optional_float(body.get("lat"), "lat", -90.0, 90.0)
        lon = _parse_optional_float(body.get("lon"), "lon", -180.0, 180.0)
        return raw_bytes, lat, lon, gps_consent

    if "multipart/form-data" in content_type:
        _check_content_length(request, MAX_FRAME_BYTES + 65536)
        form = await request.form()
        upload = form.get("file") or form.get("frame")
        if upload is None or not hasattr(upload, "read"):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Multipart file field (file or frame) is required.",
            )
        raw_bytes = await _read_upload_bounded(upload, MAX_FRAME_BYTES)
        gps_consent = _parse_bool(form.get("gps_consent"), default=False)
        lat = _parse_optional_float(form.get("lat"), "lat", -90.0, 90.0)
        lon = _parse_optional_float(form.get("lon"), "lon", -180.0, 180.0)
        return raw_bytes, lat, lon, gps_consent

    # Raw JPEG bytes (e.g., image/jpeg or application/octet-stream)
    raw_bytes = await _read_stream_bounded(request, MAX_FRAME_BYTES)
    qp = request.query_params
    gps_consent = _parse_bool(qp.get("gps_consent"), default=False)
    lat = _parse_optional_float(qp.get("lat"), "lat", -90.0, 90.0)
    lon = _parse_optional_float(qp.get("lon"), "lon", -180.0, 180.0)
    return raw_bytes, lat, lon, gps_consent


router = APIRouter(tags=["pairing"])


@router.post("/api/v1/cameras/pair-qr", response_model=PairQRResponse)
def create_pairing_qr(
    request: Request,
    payload: PairQRRequest | None = None,
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    store: PairingTokenStore = Depends(get_pairing_store),
) -> PairQRResponse:
    """Issue a one-use 256-bit QR pairing token (admin/supervisor only)."""
    _ = current_user
    camera_id, raw_token, ttl = store.issue_token(
        camera_id=payload.camera_id if payload else None,
    )
    origin = (request.headers.get("origin") or "").strip().rstrip("/")
    if (
        (payload is None or not payload.lan_ip)
        and origin.startswith("https://")
        and not any(c in origin for c in (" ", "\t", "\r", "\n", "?", "#"))
    ):
        pairing_url = f"{origin}/?pair_token={raw_token}"
    else:
        lan_ip, port = _resolve_lan_endpoint(request, payload)
        pairing_url = f"https://{lan_ip}:{port}/pair?token={raw_token}"
    return PairQRResponse(
        camera_id=camera_id,
        token=raw_token,
        expires_in_seconds=ttl,
        pairing_url=pairing_url,
    )


@router.post("/api/v1/cameras/pair/{token}/redeem", response_model=PairRedeemResponse)
def redeem_pairing_token(
    token: str,
    store: PairingTokenStore = Depends(get_pairing_store),
) -> PairRedeemResponse:
    """Validate and atomically consume a one-use pairing token."""
    try:
        camera_id, camera_token, session_ttl = store.redeem(token)
    except PairingTokenInvalidError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    except (PairingTokenReplayError, PairingTokenExpiredError) as exc:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail=str(exc),
        ) from exc

    return PairRedeemResponse(
        camera_id=camera_id,
        upload_endpoint=f"/api/v1/cameras/{camera_id}/phone-frame",
        camera_token=camera_token,
        expires_in_seconds=session_ttl,
    )


@router.post("/api/v1/cameras/{camera_id}/phone-frame", response_model=PhoneFrameResponse)
async def ingest_phone_frame(
    camera_id: str,
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_camera_bearer_scheme),
    x_camera_token: str | None = Header(default=None, alias="X-Camera-Token"),
    store: PairingTokenStore = Depends(get_pairing_store),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
) -> PhoneFrameResponse:
    """Decode, resize, and run RAM-only person count on a phone JPEG frame; enforce GPS consent."""
    session_token = ""
    if credentials is not None and credentials.scheme.lower() == "bearer":
        session_token = credentials.credentials
    elif x_camera_token:
        session_token = x_camera_token

    try:
        store.verify_camera_session(session_token, camera_id)
    except CameraSessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except CameraSessionForbiddenError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    raw_bytes, lat, lon, gps_consent = await _extract_frame_and_gps(request)
    width, height, person_count, annotated_bytes = _decode_resize_and_count_in_ram(
        raw_bytes, camera_id=camera_id
    )
    with _FRAME_LOCK:
        _LATEST_RAM_FRAMES[camera_id] = annotated_bytes
        _LATEST_RAM_COUNTS[camera_id] = person_count

    if not gps_consent:
        # Privacy-by-design: clear coordinates when camera/site GPS consent is false.
        lat = None
        lon = None

    zone_id = "zone-unassigned"
    try:
        camera = repo.update_camera_health(
            camera_id,
            health_status="healthy",
            is_active=True,
        )
        zone_id = camera.zone_id
    except EntityNotFoundError:
        pass

    # Record telemetry into repository/counts table so zone occupancy updates
    try:
        from backend.contracts import TelemetryCountEvent
        from datetime import datetime, timezone
        ev = TelemetryCountEvent(
            zone_id=zone_id,
            camera_id=camera_id,
            ts=datetime.now(timezone.utc),
            person_count=person_count,
            uncertainty_low=max(0, person_count - 1),
            uncertainty_high=person_count + 2,
            density_p_m2=round(person_count / 100.0, 2),
            is_simulated=False,
        )
        if hasattr(repo, "record_telemetry"):
            repo.record_telemetry(ev)
    except Exception:
        pass

    telemetry_data = {
        "camera_id": camera_id,
        "zone_id": zone_id,
        "count": person_count,
        "person_count": person_count,
        "fps": 2.0,
        "source_type": "PHONE",
        "lat": lat,
        "lon": lon,
        "is_simulated": False,
    }
    await ws_manager.emit("telemetry.count", telemetry_data)
    await ws_manager.emit("zone.count_updated", telemetry_data)

    return PhoneFrameResponse(
        camera_id=camera_id,
        width=width,
        height=height,
        person_count=person_count,
        lat=lat,
        lon=lon,
        gps_consent=gps_consent,
        gps_scope_note=GPS_SCOPE_NOTE,
        persisted=False,
    )


@router.post("/api/v1/cameras/{camera_id}/webcam-session", response_model=PairRedeemResponse)
def create_webcam_session(
    camera_id: str,
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    store: PairingTokenStore = Depends(get_pairing_store),
) -> PairRedeemResponse:
    """Issue a direct RAM camera session token for an operator streaming a local/browser webcam."""
    _ = current_user
    _, raw_token, _ = store.issue_token(camera_id=camera_id)
    redeemed_cam_id, camera_token, session_ttl = store.redeem(raw_token)
    return PairRedeemResponse(
        camera_id=redeemed_cam_id,
        upload_endpoint=f"/api/v1/cameras/{redeemed_cam_id}/phone-frame",
        camera_token=camera_token,
        expires_in_seconds=session_ttl,
    )


@router.get("/api/v1/cameras/{camera_id}/live.jpg")
def get_live_ram_frame(
    camera_id: str,
    token: str | None = None,
    credentials: HTTPAuthorizationCredentials | None = Depends(_camera_bearer_scheme),
) -> Response:
    """Return the latest in-RAM JPEG frame for live operator preview (never persisted)."""
    raw_jwt = credentials.credentials if credentials and credentials.scheme.lower() == "bearer" else token
    if not raw_jwt:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    decode_access_token(raw_jwt)

    with _FRAME_LOCK:
        frame_bytes = _LATEST_RAM_FRAMES.get(camera_id)
    if not frame_bytes:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No live frame in RAM yet.")
    return Response(
        content=frame_bytes,
        media_type="image/jpeg",
        headers={
            "Cache-Control": "no-store",
            "Cross-Origin-Resource-Policy": "cross-origin",
        },
    )
