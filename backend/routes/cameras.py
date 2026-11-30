"""Camera registration, health status, and credential-redacted routes."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import get_current_user, require_roles
from backend.contracts import Role, SourceType, UserClaims
from backend.database import (
    CameraRecord,
    DuplicateEntityError,
    EntityNotFoundError,
    InMemoryAegisRepository,
    get_repository,
)
from backend.ws import DashboardWebSocketManager, get_ws_manager

router = APIRouter(prefix="/api/v1/cameras", tags=["cameras"])


class CameraCreateRequest(BaseModel):
    """Request payload for registering a camera source."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str = Field(min_length=1)
    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    source_type: SourceType
    source_uri: str = Field(min_length=1)
    is_simulated: bool = False


class CameraHealthUpdateRequest(BaseModel):
    """Request payload for updating camera health status."""

    model_config = ConfigDict(extra="forbid")

    health_status: Literal["healthy", "degraded", "offline"]
    is_active: bool | None = None


class WebcamTestRequest(BaseModel):
    """Request payload for testing a local OpenCV USB/webcam device index."""

    model_config = ConfigDict(extra="forbid")

    device_index: int = Field(default=0, ge=0, le=16)


class WebcamTestResponse(BaseModel):
    """Result of probing a local OpenCV USB/webcam device index."""

    available: bool
    device_index: int
    width: int | None = None
    height: int | None = None
    deployment_mode: str
    message: str


class CameraListResponse(BaseModel):
    """List of registered cameras with redacted URIs."""

    cameras: list[CameraRecord]
    count: int


@router.get("", response_model=CameraListResponse)
def list_cameras(
    current_user: UserClaims = Depends(get_current_user),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> CameraListResponse:
    """List all registered cameras (credentials are always redacted)."""
    _ = current_user
    cameras = repo.list_cameras()
    now = datetime.now(timezone.utc)
    filtered_cameras: list[CameraRecord] = []

    for c in cameras:
        # If an ephemeral PHONE or browser USB camera has had no heartbeat or frame for over 45s, remove it
        if c.source_type == SourceType.PHONE or (c.source_type == SourceType.USB and "browser" in c.source_uri):
            last_activity = c.last_heartbeat_at or c.created_at
            if last_activity.tzinfo is None:
                last_activity = last_activity.replace(tzinfo=timezone.utc)
            if (now - last_activity).total_seconds() > 45:
                try:
                    repo.delete_camera(c.id)
                except Exception:
                    pass
                continue
        filtered_cameras.append(c)

    # Populate latest person count from counts table / cache
    try:
        from backend.pairing import _LATEST_RAM_COUNTS
        for c in filtered_cameras:
            if c.id in _LATEST_RAM_COUNTS:
                c.person_count = _LATEST_RAM_COUNTS[c.id]
    except Exception:
        pass
    return CameraListResponse(cameras=filtered_cameras, count=len(filtered_cameras))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=CameraRecord)
def create_camera(
    payload: CameraCreateRequest,
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> CameraRecord:
    """Register a camera while stripping any embedded RTSP credentials."""
    try:
        camera = repo.create_camera(
            zone_id=payload.zone_id,
            code=payload.code,
            name=payload.name,
            lat=payload.lat,
            lon=payload.lon,
            source_type=payload.source_type,
            source_uri=payload.source_uri,
            is_simulated=payload.is_simulated,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except DuplicateEntityError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="camera.created",
        resource_type="camera",
        resource_id=camera.id,
        details={
            "code": camera.code,
            "source_type": camera.source_type.value,
            "is_simulated": camera.is_simulated,
        },
    )
    return camera


@router.post("/{camera_id}/reconnect", response_model=CameraRecord)
async def reconnect_camera(
    camera_id: str,
    current_user: UserClaims = Depends(
        require_roles(Role.admin, Role.supervisor, Role.security)
    ),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
) -> CameraRecord:
    """Trigger a camera reconnect attempt and broadcast camera.health_changed."""
    return await update_camera_health(
        camera_id=camera_id,
        payload=CameraHealthUpdateRequest(health_status="healthy", is_active=True),
        current_user=current_user,
        repo=repo,
        ws_manager=ws_manager,
    )


@router.patch("/{camera_id}/health", response_model=CameraRecord)
async def update_camera_health(
    camera_id: str,
    payload: CameraHealthUpdateRequest,
    current_user: UserClaims = Depends(
        require_roles(Role.admin, Role.supervisor, Role.security)
    ),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
) -> CameraRecord:
    """Update camera health status and broadcast camera.health_changed."""
    try:
        camera = repo.update_camera_health(
            camera_id,
            health_status=payload.health_status,
            is_active=payload.is_active,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="camera.health_changed",
        resource_type="camera",
        resource_id=camera.id,
        details={"health_status": camera.health_status, "is_active": camera.is_active},
    )
    await ws_manager.emit(
        "camera.health_changed",
        {
            "camera_id": camera.id,
            "zone_id": camera.zone_id,
            "code": camera.code,
            "health_status": camera.health_status,
            "is_active": camera.is_active,
            "is_simulated": camera.is_simulated,
        },
    )
    return camera


@router.delete("/{camera_id}")
def delete_camera(
    camera_id: str,
    current_user: UserClaims = Depends(require_roles(Role.admin)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> dict[str, str]:
    """Delete a camera (admin only)."""
    deleted = repo.delete_camera(camera_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )
    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="camera.deleted",
        resource_type="camera",
        resource_id=camera_id,
    )
    return {"status": "deleted", "camera_id": camera_id}


@router.post("/test-webcam", response_model=WebcamTestResponse)
def test_webcam_index(
    payload: WebcamTestRequest,
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
) -> WebcamTestResponse:
    """Probe a local OpenCV USB/webcam device index without persisting any frame."""
    import os
    import cv2
    from backend.config import get_settings

    _ = current_user
    settings = get_settings()
    if settings.deployment_mode == "cloud":
        return WebcamTestResponse(
            available=False,
            device_index=payload.device_index,
            deployment_mode=settings.deployment_mode,
            message=(
                "Cloud backend cannot access local USB webcams. Run Aegis directly on Windows "
                "(outside Docker Desktop) or use the local Windows edge pipeline."
            ),
        )

    backend_flag = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
    cap = cv2.VideoCapture(payload.device_index, backend_flag)
    if not cap.isOpened():
        cap.release()
        cap = cv2.VideoCapture(payload.device_index)
    if not cap.isOpened():
        cap.release()
        return WebcamTestResponse(
            available=False,
            device_index=payload.device_index,
            deployment_mode=settings.deployment_mode,
            message=f"No webcam opened at device index {payload.device_index}.",
        )
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None or frame.size == 0:
        return WebcamTestResponse(
            available=False,
            device_index=payload.device_index,
            deployment_mode=settings.deployment_mode,
            message=f"Device index {payload.device_index} opened but returned no frame.",
        )
    height, width = frame.shape[:2]
    return WebcamTestResponse(
        available=True,
        device_index=payload.device_index,
        width=int(width),
        height=int(height),
        deployment_mode=settings.deployment_mode,
        message=f"Webcam index {payload.device_index} ready ({width}x{height}).",
    )
