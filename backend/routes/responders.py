"""Responder availability and consent-gated GPS location routes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import get_current_user, require_roles
from backend.contracts import ResponderLocationUpdate, Role, UserClaims
from backend.database import (
    DuplicateEntityError,
    EntityNotFoundError,
    InMemoryAegisRepository,
    ResponderRecord,
    get_repository,
)
from backend.ws import DashboardWebSocketManager, get_ws_manager

router = APIRouter(prefix="/api/v1/responders", tags=["responders"])


class ResponderCreateRequest(BaseModel):
    """Request payload for creating a responder profile."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1)
    full_name: str = Field(min_length=1)
    role: Role
    gps_consent: bool = False
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    is_available: bool = False


class ResponderAvailabilityRequest(BaseModel):
    """Request payload for updating responder availability."""

    model_config = ConfigDict(extra="forbid")

    is_available: bool
    assigned_incident_id: str | None = None


class ResponderLocationRequest(BaseModel):
    """Request payload for consent-gated responder GPS updates."""

    model_config = ConfigDict(extra="forbid")

    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    gps_consent: bool
    location_updated_at: datetime | None = None


class ResponderView(ResponderRecord):
    """Responder response model including computed GPS staleness flag."""

    is_stale: bool = True


class ResponderListResponse(BaseModel):
    """List of responders with availability and consent-gated location."""

    responders: list[ResponderView]
    count: int


def _to_view(record: ResponderRecord) -> ResponderView:
    return ResponderView(
        **record.model_dump(),
        is_stale=record.is_location_stale(),
    )


@router.get("", response_model=ResponderListResponse)
def list_responders(
    current_user: UserClaims = Depends(get_current_user),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> ResponderListResponse:
    """List all responders with computed GPS staleness."""
    _ = current_user
    responders = [_to_view(r) for r in repo.list_responders()]
    return ResponderListResponse(responders=responders, count=len(responders))


@router.get("/{responder_id}", response_model=ResponderView)
def get_responder(
    responder_id: str,
    current_user: UserClaims = Depends(get_current_user),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> ResponderView:
    """Return a single responder profile with computed GPS staleness."""
    _ = current_user
    for r in repo.list_responders():
        if r.id == responder_id:
            return _to_view(r)
    raise HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"Responder {responder_id} not found",
    )


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ResponderView)
def create_responder(
    payload: ResponderCreateRequest,
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> ResponderView:
    """Create a responder profile (admin/supervisor only)."""
    try:
        record = repo.create_responder(
            username=payload.username,
            full_name=payload.full_name,
            role=payload.role,
            gps_consent=payload.gps_consent,
            lat=payload.lat,
            lon=payload.lon,
            is_available=payload.is_available,
        )
    except DuplicateEntityError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="responder.created",
        resource_type="responder",
        resource_id=record.id,
        details={"username": record.username, "role": record.role.value},
    )
    return _to_view(record)


@router.patch("/{responder_id}/availability", response_model=ResponderView)
def update_availability(
    responder_id: str,
    payload: ResponderAvailabilityRequest,
    current_user: UserClaims = Depends(get_current_user),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> ResponderView:
    """Update a responder's availability status (self or admin/supervisor only)."""
    if current_user.sub != responder_id and current_user.role not in {
        Role.admin,
        Role.supervisor,
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update another responder's availability.",
        )
    try:
        record = repo.update_responder_availability(
            responder_id,
            is_available=payload.is_available,
            assigned_incident_id=payload.assigned_incident_id,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="responder.availability_updated",
        resource_type="responder",
        resource_id=record.id,
        details={"is_available": record.is_available},
    )
    return _to_view(record)


@router.post("/{responder_id}/location", response_model=ResponderView)
async def update_location(
    responder_id: str,
    payload: ResponderLocationRequest,
    current_user: UserClaims = Depends(get_current_user),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
) -> ResponderView:
    """Update responder GPS location while strictly enforcing gps_consent."""
    if current_user.sub != responder_id and current_user.role not in {
        Role.admin,
        Role.supervisor,
    }:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to update another responder's location.",
        )
    now_utc = datetime.now(timezone.utc)
    updated_at = payload.location_updated_at or now_utc
    if updated_at.tzinfo is None:
        updated_at = updated_at.replace(tzinfo=timezone.utc)
    if updated_at > now_utc + timedelta(seconds=30):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="location_updated_at cannot be more than 30 seconds in the future.",
        )

    try:
        validated = ResponderLocationUpdate(
            responder_id=responder_id,
            lat=payload.lat,
            lon=payload.lon,
            gps_consent=payload.gps_consent,
            location_updated_at=updated_at,
        )
        record = repo.update_responder_location(
            responder_id,
            gps_consent=validated.gps_consent,
            lat=validated.lat,
            lon=validated.lon,
            location_updated_at=validated.location_updated_at if validated.gps_consent else None,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    view = _to_view(record)
    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="responder.location_updated",
        resource_type="responder",
        resource_id=record.id,
        details={"gps_consent": view.gps_consent, "is_stale": view.is_stale},
    )
    await ws_manager.emit(
        "responder.location_updated",
        {
            "responder_id": view.id,
            "gps_consent": view.gps_consent,
            "lat": view.lat,
            "lon": view.lon,
            "location_updated_at": (
                view.location_updated_at.isoformat() if view.location_updated_at else None
            ),
            "is_stale": view.is_stale,
        },
    )
    return view
