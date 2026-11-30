"""Zone management and bathing-ghat scenario seeding routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import get_current_user, require_roles
from backend.contracts import Role, UserClaims, ZoneType
from backend.database import (
    DuplicateEntityError,
    EntityNotFoundError,
    InMemoryAegisRepository,
    ZoneRecord,
    get_repository,
)

router = APIRouter(prefix="/api/v1/zones", tags=["zones"])


class ZoneCreateRequest(BaseModel):
    """Request payload for creating a spatial zone."""

    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1)
    name: str = Field(min_length=1)
    zone_type: ZoneType = ZoneType.general
    capacity: int = Field(ge=0)
    area_m2: float = Field(gt=0.0)
    polygon: list[list[float]] = Field(default_factory=list)
    is_simulated: bool = False


class ZoneUpdateRequest(BaseModel):
    """Request payload for updating a spatial zone."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1)
    zone_type: ZoneType | None = None
    capacity: int | None = Field(default=None, ge=0)
    area_m2: float | None = Field(default=None, gt=0.0)
    polygon: list[list[float]] | None = None


class ZoneListResponse(BaseModel):
    """List of configured spatial zones."""

    zones: list[ZoneRecord]
    count: int


@router.get("", response_model=ZoneListResponse)
def list_zones(
    current_user: UserClaims = Depends(get_current_user),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> ZoneListResponse:
    """List all spatial zones for authenticated users."""
    _ = current_user
    zones = repo.list_zones()
    return ZoneListResponse(zones=zones, count=len(zones))


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ZoneRecord)
def create_zone(
    payload: ZoneCreateRequest,
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> ZoneRecord:
    """Create a new spatial zone (admin/supervisor only)."""
    try:
        zone = repo.create_zone(
            code=payload.code,
            name=payload.name,
            zone_type=payload.zone_type,
            capacity=payload.capacity,
            area_m2=payload.area_m2,
            polygon=payload.polygon,
            is_simulated=payload.is_simulated,
        )
    except DuplicateEntityError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="zone.created",
        resource_type="zone",
        resource_id=zone.id,
        details={"code": zone.code, "capacity": zone.capacity},
    )
    return zone


@router.patch("/{zone_id}", response_model=ZoneRecord)
def update_zone(
    zone_id: str,
    payload: ZoneUpdateRequest,
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> ZoneRecord:
    """Update a spatial zone's metadata or capacity (admin/supervisor only)."""
    try:
        zone = repo.update_zone(
            zone_id,
            name=payload.name,
            zone_type=payload.zone_type,
            capacity=payload.capacity,
            area_m2=payload.area_m2,
            polygon=payload.polygon,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="zone.updated",
        resource_type="zone",
        resource_id=zone.id,
        details=payload.model_dump(exclude_none=True, mode="json"),
    )
    return zone


@router.post("/seed-ghat")
def seed_ghat_scenario(
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> dict[str, Any]:
    """Seed the bathing-ghat demo scenario with simulated zones, cameras, and counts."""
    result = repo.seed_ghat_scenario()
    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="zone.seed_ghat",
        resource_type="scenario",
        resource_id="bathing-ghat",
        details={
            "zones_seeded": result["zones_seeded"],
            "cameras_seeded": result["cameras_seeded"],
            "is_simulated": True,
        },
    )
    return result
