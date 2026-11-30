"""Incident lifecycle FSM routes with audit logging and WebSocket events."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import get_current_user, require_roles
from backend.contracts import IncidentStatus, Role, UserClaims
from backend.database import (
    EntityNotFoundError,
    IncidentRecord,
    InMemoryAegisRepository,
    InvalidStateTransitionError,
    get_repository,
)
from backend.ws import DashboardWebSocketManager, get_ws_manager

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])


class IncidentCreateRequest(BaseModel):
    """Request payload for creating a crowd safety incident."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str = Field(min_length=1)
    severity: Literal["low", "medium", "high", "critical"]
    title: str = Field(min_length=1)
    description: str | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)


class IncidentAssignRequest(BaseModel):
    """Request payload for assigning a responder to an incident."""

    model_config = ConfigDict(extra="forbid")

    responder_id: str = Field(min_length=1)


class IncidentListResponse(BaseModel):
    """List of crowd safety incidents."""

    incidents: list[IncidentRecord]
    count: int


@router.get("", response_model=IncidentListResponse)
def list_incidents(
    status_filter: IncidentStatus | None = Query(default=None, alias="status"),
    zone_id: str | None = Query(default=None),
    current_user: UserClaims = Depends(get_current_user),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> IncidentListResponse:
    """List incidents with optional status and zone filters."""
    _ = current_user
    incidents = repo.list_incidents(status=status_filter, zone_id=zone_id)
    return IncidentListResponse(incidents=incidents, count=len(incidents))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=IncidentRecord)
async def create_incident(
    payload: IncidentCreateRequest,
    current_user: UserClaims = Depends(
        require_roles(Role.admin, Role.supervisor, Role.security, Role.medical)
    ),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
) -> IncidentRecord:
    """Create a new incident in the Created state."""
    try:
        incident = repo.create_incident(
            zone_id=payload.zone_id,
            severity=payload.severity,
            title=payload.title,
            description=payload.description,
            lat=payload.lat,
            lon=payload.lon,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="incident.created",
        resource_type="incident",
        resource_id=incident.id,
        details={"zone_id": incident.zone_id, "severity": incident.severity},
    )
    await ws_manager.emit(
        "incident.state_changed",
        {
            "incident_id": incident.id,
            "zone_id": incident.zone_id,
            "status": incident.status.value,
            "severity": incident.severity,
            "title": incident.title,
        },
    )
    return incident


@router.post("/{incident_id}/ack", response_model=IncidentRecord)
@router.post("/{incident_id}/acknowledge", response_model=IncidentRecord)
async def acknowledge_incident(
    incident_id: str,
    current_user: UserClaims = Depends(
        require_roles(Role.admin, Role.supervisor, Role.security, Role.medical)
    ),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
) -> IncidentRecord:
    """Acknowledge an incident (Created/Notified -> Acknowledged)."""
    return await _transition_and_notify(
        incident_id=incident_id,
        target_status=IncidentStatus.Acknowledged,
        current_user=current_user,
        repo=repo,
        ws_manager=ws_manager,
    )


@router.post("/{incident_id}/assign", response_model=IncidentRecord)
async def assign_incident(
    incident_id: str,
    payload: IncidentAssignRequest,
    current_user: UserClaims = Depends(
        require_roles(Role.admin, Role.supervisor, Role.security, Role.medical)
    ),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
) -> IncidentRecord:
    """Assign a responder to an incident (Acknowledged -> Assigned)."""
    return await _transition_and_notify(
        incident_id=incident_id,
        target_status=IncidentStatus.Assigned,
        current_user=current_user,
        repo=repo,
        ws_manager=ws_manager,
        responder_id=payload.responder_id,
    )


@router.post("/{incident_id}/resolve", response_model=IncidentRecord)
async def resolve_incident(
    incident_id: str,
    current_user: UserClaims = Depends(
        require_roles(Role.admin, Role.supervisor, Role.security, Role.medical)
    ),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
) -> IncidentRecord:
    """Resolve an incident (Assigned/Acknowledged -> Resolved)."""
    return await _transition_and_notify(
        incident_id=incident_id,
        target_status=IncidentStatus.Resolved,
        current_user=current_user,
        repo=repo,
        ws_manager=ws_manager,
    )


async def _transition_and_notify(
    *,
    incident_id: str,
    target_status: IncidentStatus,
    current_user: UserClaims,
    repo: InMemoryAegisRepository,
    ws_manager: DashboardWebSocketManager,
    responder_id: str | None = None,
) -> IncidentRecord:
    try:
        incident = repo.transition_incident(
            incident_id,
            target_status=target_status,
            actor_id=current_user.sub,
            responder_id=responder_id,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action=f"incident.{target_status.value.lower()}",
        resource_type="incident",
        resource_id=incident.id,
        details={
            "status": incident.status.value,
            "responder_id": responder_id,
        },
    )
    await ws_manager.emit(
        "incident.state_changed",
        {
            "incident_id": incident.id,
            "zone_id": incident.zone_id,
            "status": incident.status.value,
            "severity": incident.severity,
            "assigned_responder_id": incident.assigned_responder_id,
        },
    )
    return incident
