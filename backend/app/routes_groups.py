"""Venue, Camera Group (Building/Floor/Zone), Camera Linking, Floor-Plan Upload, and Group Dashboard APIs."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .config import get_settings
from .db import get_db
from .models import AdminAccount, Alert, Camera, CameraGroup, Incident, OccupancySnapshot, Venue
from .rbac import assert_camera_access, assert_venue_access, get_authorized_venue_ids
from .routes_auth import get_current_admin
from .routes_cameras import _serialize_camera
from .vision_bridge import get_worker

router = APIRouter(prefix="/api/v1", tags=["venues-groups"])


class VenueUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    venue_type: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=255)


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    kind: str = Field(default="floor", pattern="^(floor|zone|area|building)$")
    sort_order: int = 0
    area_m2: float | None = Field(default=None, gt=0.1)
    capacity_limit: int | None = Field(default=None, ge=1)
    venue_id: str | None = None


class GroupUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    kind: str | None = Field(default=None, pattern="^(floor|zone|area|building)$")
    sort_order: int | None = None
    area_m2: float | None = Field(default=None, gt=0.1)
    capacity_limit: int | None = Field(default=None, ge=1)


class GroupReorderBody(BaseModel):
    group_ids: list[str]


class LinkCamerasBody(BaseModel):
    camera_ids: list[str]


def _get_or_create_venue(db: Session) -> Venue:
    v = db.query(Venue).first()
    if not v:
        v = Venue(name="CrowdSafety Venue", venue_type="hall")
        db.add(v)
        db.commit()
        db.refresh(v)
    return v


def _group_metrics(group: CameraGroup, db: Session) -> dict:
    cams = db.query(Camera).filter(Camera.group_id == group.id).all()
    occupancy = 0
    online_count = 0
    cam_limits_sum = 0
    for cam in cams:
        w = get_worker(cam.id)
        st = w.metrics.status if w else cam.status
        if st == "online":
            online_count += 1
        occupancy += w.metrics.tracks_count if w else 0
        cam_limits_sum += cam.max_limit or 50

    capacity = group.capacity_limit if group.capacity_limit is not None else (cam_limits_sum if cams else 50)
    util_pct = round((occupancy / capacity) * 100.0, 1) if capacity > 0 else 0.0

    if cams and online_count == 0:
        status_label = "Offline"
    elif util_pct >= 90.0:
        status_label = "Critical"
    elif util_pct >= 70.0:
        status_label = "Warning"
    else:
        status_label = "Normal"

    return {
        "id": group.id,
        "venue_id": group.venue_id,
        "name": group.name,
        "kind": group.kind,
        "sort_order": group.sort_order,
        "floor_plan_image": group.floor_plan_image,
        "area_m2": group.area_m2,
        "capacity_limit": group.capacity_limit,
        "effective_capacity": capacity,
        "occupancy": occupancy,
        "utilization_pct": util_pct,
        "camera_count": len(cams),
        "online_count": online_count,
        "status": status_label,
    }


@router.get("/venue")
def get_venue(admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    v = _get_or_create_venue(db)
    return {"id": v.id, "name": v.name, "venue_type": v.venue_type, "address": v.address}


@router.put("/venue")
def update_venue(
    body: VenueUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    v = _get_or_create_venue(db)
    for k, val in body.model_dump(exclude_none=True).items():
        setattr(v, k, val)
    db.commit()
    db.refresh(v)
    record_audit(db, actor=admin.username, action="venue.updated", target_type="venue", target_id=v.id, ip_address=request.client.host if request.client else "")
    return {"id": v.id, "name": v.name, "venue_type": v.venue_type, "address": v.address}


@router.get("/venue/overview")
def venue_overview(
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    if venue_id:
        assert_venue_access(db, admin, venue_id)
        v = db.query(Venue).filter(Venue.id == venue_id).first() or _get_or_create_venue(db)
        groups = db.query(CameraGroup).filter(CameraGroup.venue_id == venue_id).order_by(CameraGroup.sort_order.asc(), CameraGroup.created_at.asc()).all()
    else:
        allowed = get_authorized_venue_ids(db, admin)
        v = _get_or_create_venue(db)
        gq = db.query(CameraGroup)
        if allowed is not None:
            gq = gq.filter(CameraGroup.venue_id.in_(allowed)) if allowed else gq.filter(False)
        groups = gq.order_by(CameraGroup.sort_order.asc(), CameraGroup.created_at.asc()).all()
    group_cards = [_group_metrics(g, db) for g in groups]
    allowed = get_authorized_venue_ids(db, admin)
    unassigned = db.query(Camera).filter(Camera.group_id.is_(None)).all() if allowed is None else []
    return {
        "venue": {"id": v.id, "name": v.name, "venue_type": v.venue_type, "address": v.address},
        "groups": group_cards,
        "unassigned_cameras": [_serialize_camera(c) for c in unassigned],
    }


@router.get("/groups")
def list_groups(
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    gq = db.query(CameraGroup)
    if venue_id:
        assert_venue_access(db, admin, venue_id)
        gq = gq.filter(CameraGroup.venue_id == venue_id)
    else:
        allowed = get_authorized_venue_ids(db, admin)
        if allowed is not None:
            gq = gq.filter(CameraGroup.venue_id.in_(allowed)) if allowed else gq.filter(False)
    groups = gq.order_by(CameraGroup.sort_order.asc(), CameraGroup.created_at.asc()).all()
    return {"items": [_group_metrics(g, db) for g in groups]}


@router.post("/groups", status_code=status.HTTP_201_CREATED)
def create_group(
    body: GroupCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    if body.venue_id:
        assert_venue_access(db, admin, body.venue_id)
        v = db.query(Venue).filter(Venue.id == body.venue_id).first()
        if not v:
            raise HTTPException(status_code=404, detail="Venue not found")
        target_venue_id = v.id
    else:
        allowed = get_authorized_venue_ids(db, admin)
        if allowed is None:
            target_venue_id = _get_or_create_venue(db).id
        elif len(allowed) == 1:
            target_venue_id = next(iter(allowed))
        elif len(allowed) > 1:
            raise HTTPException(status_code=400, detail="Explicit venue_id is required when creating a group with multi-venue access")
        else:
            raise HTTPException(status_code=403, detail="No authorized venue available")
    g = CameraGroup(venue_id=target_venue_id, **body.model_dump(exclude={"venue_id"}))
    db.add(g)
    db.commit()
    db.refresh(g)
    record_audit(db, actor=admin.username, action="group.created", target_type="group", target_id=g.id, details={"name": g.name, "kind": g.kind}, ip_address=request.client.host if request.client else "")
    return _group_metrics(g, db)


@router.patch("/groups/{group_id}")
def update_group(
    group_id: str,
    body: GroupUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    g = db.query(CameraGroup).filter(CameraGroup.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Group not found")
    assert_venue_access(db, admin, g.venue_id)
    for k, val in body.model_dump(exclude_none=True).items():
        setattr(g, k, val)
    db.commit()
    db.refresh(g)
    record_audit(db, actor=admin.username, action="group.updated", target_type="group", target_id=g.id, ip_address=request.client.host if request.client else "")
    return _group_metrics(g, db)


@router.delete("/groups/{group_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_group(
    group_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> None:
    g = db.query(CameraGroup).filter(CameraGroup.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Group not found")
    assert_venue_access(db, admin, g.venue_id)
    db.query(Camera).filter(Camera.group_id == group_id).update({"group_id": None})
    db.delete(g)
    db.commit()
    record_audit(db, actor=admin.username, action="group.deleted", target_type="group", target_id=group_id, ip_address=request.client.host if request.client else "")


@router.post("/groups/reorder")
def reorder_groups(
    body: GroupReorderBody,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    # Validate all target groups before mutating any sort_order (atomic cross-venue rejection)
    for gid in body.group_ids:
        g = db.query(CameraGroup).filter(CameraGroup.id == gid).first()
        if not g:
            raise HTTPException(status_code=404, detail=f"Group not found: {gid}")
        assert_venue_access(db, admin, g.venue_id)
    for idx, gid in enumerate(body.group_ids):
        db.query(CameraGroup).filter(CameraGroup.id == gid).update({"sort_order": idx})
    db.commit()
    return {"ok": True}


@router.post("/groups/{group_id}/cameras")
def link_cameras_to_group(
    group_id: str,
    body: LinkCamerasBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    g = db.query(CameraGroup).filter(CameraGroup.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Group not found")
    assert_venue_access(db, admin, g.venue_id)
    for cid in body.camera_ids:
        assert_camera_access(db, admin, cid)
    db.query(Camera).filter(Camera.group_id == group_id).update({"group_id": None})
    if body.camera_ids:
        db.query(Camera).filter(Camera.id.in_(body.camera_ids)).update({"group_id": group_id}, synchronize_session=False)
    db.commit()
    record_audit(db, actor=admin.username, action="group.cameras_linked", target_type="group", target_id=group_id, details={"camera_ids": body.camera_ids}, ip_address=request.client.host if request.client else "")
    return _group_metrics(g, db)


@router.post("/groups/{group_id}/floor-plan")
def upload_group_floor_plan(
    group_id: str,
    file: UploadFile = File(...),
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    g = db.query(CameraGroup).filter(CameraGroup.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Group not found")
    assert_venue_access(db, admin, g.venue_id)
    ext = Path(file.filename or "").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail="Floor plan must be PNG, JPG, or WEBP")
    folder = Path(get_settings().media_dir) / "floorplans"
    folder.mkdir(parents=True, exist_ok=True)
    filename = f"{group_id}_{uuid.uuid4().hex[:8]}{ext}"
    data = file.file.read(10 * 1024 * 1024 + 1)
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Floor plan exceeds 10 MB")
    (folder / filename).write_bytes(data)
    g.floor_plan_image = f"floorplans/{filename}"
    db.commit()
    return {"floor_plan_image": g.floor_plan_image}


@router.get("/groups/{group_id}/dashboard")
def get_group_dashboard(
    group_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    g = db.query(CameraGroup).filter(CameraGroup.id == group_id).first()
    if not g:
        raise HTTPException(status_code=404, detail="Group not found")
    assert_venue_access(db, admin, g.venue_id)
    summary = _group_metrics(g, db)
    cams = db.query(Camera).filter(Camera.group_id == group_id).all()
    cam_ids = [c.id for c in cams]

    alerts = []
    incidents = []
    trend = []
    if cam_ids:
        alerts = [
            {
                "id": a.id,
                "alert_type": a.alert_type,
                "severity": a.severity,
                "status": a.status,
                "explanation": a.explanation,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in db.query(Alert).filter(Alert.camera_id.in_(cam_ids)).order_by(Alert.created_at.desc()).limit(20).all()
        ]
        incidents = [
            {
                "id": i.id,
                "code": i.code,
                "title": i.title,
                "severity": i.severity,
                "status": i.status,
                "created_at": i.created_at.isoformat() if i.created_at else None,
            }
            for i in db.query(Incident).filter(Incident.camera_id.in_(cam_ids)).order_by(Incident.created_at.desc()).limit(20).all()
        ]
        cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
        snaps = (
            db.query(OccupancySnapshot)
            .filter(OccupancySnapshot.camera_id.in_(cam_ids), OccupancySnapshot.captured_at >= cutoff)
            .order_by(OccupancySnapshot.captured_at.asc())
            .limit(60)
            .all()
        )
        trend = [{"timestamp": s.captured_at.isoformat() if s.captured_at else "", "occupancy": s.occupancy} for s in snaps]

    occs = [t["occupancy"] for t in trend] or [summary["occupancy"]]
    return {
        "group": summary,
        "cameras": [_serialize_camera(c) for c in cams],
        "alerts": alerts,
        "incidents": incidents,
        "trend": trend,
        "peak": max(occs),
        "average": round(sum(occs) / len(occs), 1),
    }
