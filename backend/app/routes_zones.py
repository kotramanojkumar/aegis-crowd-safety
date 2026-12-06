"""Zones and Tripwires CRUD endpoints with live worker geometry sync."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .db import get_db
from .models import AdminAccount, Camera, Tripwire, Zone
from .rbac import assert_camera_access, resolve_scoped_camera_ids
from .routes_auth import get_current_admin
from .vision_bridge import sync_camera_geometry

router = APIRouter(prefix="/api/v1", tags=["zones-tripwires"])


class ZoneCreate(BaseModel):
    camera_id: str
    name: str = Field(min_length=2, max_length=100)
    zone_type: str = Field(
        default="normal",
        pattern="^(normal|high_density|danger|restricted|entry_exit|emergency|medical|queue|monitoring)$",
    )
    polygon_norm: list[list[float]] = Field(min_length=3)
    area_sqm: float = Field(default=20.0, gt=0.1, le=100000.0)
    max_occupancy: int = Field(default=30, ge=1, le=50000)
    density_limit: float = Field(default=3.5, gt=0.05, le=20.0)
    dwell_limit_sec: int = Field(default=60, ge=5, le=86400)
    is_calibrated: bool = True


class ZoneUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    zone_type: str | None = Field(
        default=None,
        pattern="^(normal|high_density|danger|restricted|entry_exit|emergency|medical|queue|monitoring)$",
    )
    polygon_norm: list[list[float]] | None = Field(default=None, min_length=3)
    area_sqm: float | None = Field(default=None, gt=0.1, le=100000.0)
    max_occupancy: int | None = Field(default=None, ge=1, le=50000)
    density_limit: float | None = Field(default=None, gt=0.05, le=20.0)
    dwell_limit_sec: int | None = Field(default=None, ge=5, le=86400)
    is_calibrated: bool | None = None
    active: bool | None = None


class TripwireCreate(BaseModel):
    camera_id: str
    name: str = Field(min_length=2, max_length=100)
    line_norm: list[list[float]] = Field(min_length=2, max_length=2)
    direction_vec: list[float] = Field(default_factory=lambda: [0.0, -1.0], min_length=2, max_length=2)


class TripwireUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    line_norm: list[list[float]] | None = Field(default=None, min_length=2, max_length=2)
    direction_vec: list[float] | None = Field(default=None, min_length=2, max_length=2)
    active: bool | None = None


def _serialize_zone(z: Zone) -> dict:
    return {
        "id": z.id,
        "camera_id": z.camera_id,
        "name": z.name,
        "zone_type": z.zone_type,
        "polygon_norm": z.polygon_norm,
        "area_sqm": z.area_sqm,
        "max_occupancy": z.max_occupancy,
        "density_limit": z.density_limit,
        "dwell_limit_sec": z.dwell_limit_sec,
        "is_calibrated": z.is_calibrated,
        "active": z.active,
    }


def _serialize_tripwire(tw: Tripwire) -> dict:
    return {
        "id": tw.id,
        "camera_id": tw.camera_id,
        "name": tw.name,
        "line_norm": tw.line_norm,
        "direction_vec": tw.direction_vec,
        "active": tw.active,
    }


@router.get("/zones")
def list_zones(
    camera_id: str | None = None,
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    if cam_ids is not None and not cam_ids:
        return {"items": []}
    q = db.query(Zone)
    if cam_ids is not None:
        q = q.filter(Zone.camera_id.in_(cam_ids))
    if camera_id:
        q = q.filter(Zone.camera_id == camera_id)
    return {"items": [_serialize_zone(z) for z in q.all()]}


def _validate_polygon_norm(polygon: list[list[float]]) -> None:
    if len(polygon) < 3:
        raise HTTPException(status_code=422, detail="Zone polygon must have at least 3 vertices")
    for pt in polygon:
        if len(pt) != 2 or not (0.0 <= pt[0] <= 1.0 and 0.0 <= pt[1] <= 1.0):
            raise HTTPException(status_code=422, detail="Polygon vertices must be normalized [x, y] in [0, 1]")
    # Shoelace area check to reject zero-area / collinear polygons
    area = 0.0
    n = len(polygon)
    for i in range(n):
        x1, y1 = polygon[i]
        x2, y2 = polygon[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    if abs(area) * 0.5 < 1e-4:
        raise HTTPException(status_code=422, detail="Zone polygon area is too small or degenerate")


@router.post("/zones", status_code=status.HTTP_201_CREATED)
def create_zone(
    body: ZoneCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    if not db.query(Camera).filter(Camera.id == body.camera_id).first():
        raise HTTPException(status_code=404, detail="Camera not found")
    assert_camera_access(db, admin, body.camera_id)
    _validate_polygon_norm(body.polygon_norm)
    zone = Zone(**body.model_dump())
    db.add(zone)
    db.commit()
    db.refresh(zone)
    sync_camera_geometry(zone.camera_id, db)
    record_audit(
        db,
        actor=admin.username,
        action="zone.created",
        target_type="zone",
        target_id=zone.id,
        details={"name": zone.name, "zone_type": zone.zone_type},
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_zone(zone)


@router.patch("/zones/{zone_id}")
def update_zone(
    zone_id: str,
    body: ZoneUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    zone = db.query(Zone).filter(Zone.id == zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    assert_camera_access(db, admin, zone.camera_id)
    if body.polygon_norm is not None:
        _validate_polygon_norm(body.polygon_norm)
    for field, val in body.model_dump(exclude_none=True).items():
        setattr(zone, field, val)
    db.commit()
    db.refresh(zone)
    sync_camera_geometry(zone.camera_id, db)
    record_audit(
        db,
        actor=admin.username,
        action="zone.updated",
        target_type="zone",
        target_id=zone.id,
        details=body.model_dump(exclude_none=True),
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_zone(zone)


@router.delete("/zones/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(
    zone_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> None:
    zone = db.query(Zone).filter(Zone.id == zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    assert_camera_access(db, admin, zone.camera_id)
    cam_id = zone.camera_id
    db.delete(zone)
    db.commit()
    sync_camera_geometry(cam_id, db)
    record_audit(
        db,
        actor=admin.username,
        action="zone.deleted",
        target_type="zone",
        target_id=zone_id,
        ip_address=request.client.host if request.client else "",
    )


@router.get("/tripwires")
def list_tripwires(
    camera_id: str | None = None,
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    if cam_ids is not None and not cam_ids:
        return {"items": []}
    q = db.query(Tripwire)
    if cam_ids is not None:
        q = q.filter(Tripwire.camera_id.in_(cam_ids))
    if camera_id:
        q = q.filter(Tripwire.camera_id == camera_id)
    return {"items": [_serialize_tripwire(tw) for tw in q.all()]}


@router.post("/tripwires", status_code=status.HTTP_201_CREATED)
def create_tripwire(
    body: TripwireCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    if not db.query(Camera).filter(Camera.id == body.camera_id).first():
        raise HTTPException(status_code=404, detail="Camera not found")
    assert_camera_access(db, admin, body.camera_id)
    tw = Tripwire(**body.model_dump())
    db.add(tw)
    db.commit()
    db.refresh(tw)
    sync_camera_geometry(tw.camera_id, db)
    record_audit(
        db,
        actor=admin.username,
        action="tripwire.created",
        target_type="tripwire",
        target_id=tw.id,
        details={"name": tw.name},
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_tripwire(tw)


@router.patch("/tripwires/{tripwire_id}")
def update_tripwire(
    tripwire_id: str,
    body: TripwireUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    tw = db.query(Tripwire).filter(Tripwire.id == tripwire_id).first()
    if not tw:
        raise HTTPException(status_code=404, detail="Tripwire not found")
    assert_camera_access(db, admin, tw.camera_id)
    for field, val in body.model_dump(exclude_none=True).items():
        setattr(tw, field, val)
    db.commit()
    db.refresh(tw)
    sync_camera_geometry(tw.camera_id, db)
    return _serialize_tripwire(tw)


@router.delete("/tripwires/{tripwire_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_tripwire(
    tripwire_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> None:
    tw = db.query(Tripwire).filter(Tripwire.id == tripwire_id).first()
    if not tw:
        raise HTTPException(status_code=404, detail="Tripwire not found")
    assert_camera_access(db, admin, tw.camera_id)
    cam_id = tw.camera_id
    db.delete(tw)
    db.commit()
    sync_camera_geometry(cam_id, db)
    record_audit(
        db,
        actor=admin.username,
        action="tripwire.deleted",
        target_type="tripwire",
        target_id=tripwire_id,
        ip_address=request.client.host if request.client else "",
    )
