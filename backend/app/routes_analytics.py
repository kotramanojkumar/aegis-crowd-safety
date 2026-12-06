"""Analytics, heatmap, congestion prediction, evacuation exit ranking, and CSV/PDF exports."""
from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from .db import get_db
from .models import AdminAccount, Camera, Incident, OccupancySnapshot, Zone
from .pdf_report import build_text_pdf
from .rbac import get_authorized_venue_ids, resolve_scoped_camera_ids
from .routes_auth import get_current_admin
from .vision_bridge import get_live_telemetry

router = APIRouter(prefix="/api/v1", tags=["analytics"])


@router.get("/analytics/overview")
def analytics_overview(
    window_hours: int = Query(default=24, ge=1, le=168),
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
    snap_q = db.query(OccupancySnapshot).filter(OccupancySnapshot.captured_at >= cutoff)
    if cam_ids is not None:
        snap_q = snap_q.filter(OccupancySnapshot.camera_id.in_(cam_ids)) if cam_ids else snap_q.filter(False)
    snaps = list(reversed(snap_q.order_by(OccupancySnapshot.captured_at.desc()).limit(60).all()))
    peak_q = db.query(func.max(OccupancySnapshot.occupancy)).filter(OccupancySnapshot.captured_at >= cutoff)
    if cam_ids is not None:
        peak_q = peak_q.filter(OccupancySnapshot.camera_id.in_(cam_ids)) if cam_ids else peak_q.filter(False)
    peak_db = peak_q.scalar()
    inc_q = db.query(Incident).filter(Incident.created_at >= cutoff)
    if venue_id:
        inc_q = inc_q.filter(Incident.venue_id == venue_id)
    else:
        allowed_venues = get_authorized_venue_ids(db, admin)
        if allowed_venues is not None:
            inc_q = inc_q.filter(Incident.venue_id.in_(allowed_venues)) if allowed_venues else inc_q.filter(False)
    incidents = inc_q.all()
    live = get_live_telemetry(db, camera_ids=cam_ids)

    series = [
        {
            "timestamp": s.captured_at.isoformat() if s.captured_at else "",
            "occupancy": s.occupancy,
            "entries": s.entries_count,
            "exits": s.exits_count,
            "density_sqm": s.density_sqm,
        }
        for s in snaps
    ]
    peak_occ = peak_db if peak_db is not None else live["venue"]["total_occupancy"]
    return {
        "window_hours": window_hours,
        "peak_occupancy": peak_occ,
        "total_incidents": len(incidents),
        "live": live["venue"],
        "series": series,
    }


@router.get("/analytics/heatmap")
def analytics_heatmap(
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    live = get_live_telemetry(db, camera_ids=cam_ids)
    cams = {c.id: c for c in db.query(Camera).all()}
    points = []
    for c_item in live["cameras"]:
        cam = cams.get(c_item["camera_id"])
        pos = (cam.map_position if cam and isinstance(cam.map_position, dict) else {"x": 0.5, "y": 0.5})
        points.append(
            {
                "camera_id": c_item["camera_id"],
                "name": c_item["name"],
                "x": float(pos.get("x", 0.5)),
                "y": float(pos.get("y", 0.5)),
                "gps_lat": cam.gps_lat if cam else None,
                "gps_lng": cam.gps_lng if cam else None,
                "occupancy": c_item["tracks_count"],
                "intensity": min(1.0, c_item["tracks_count"] / 15.0),
            }
        )
    return {"points": points}


@router.get("/analytics/prediction")
def analytics_prediction(
    horizon_min: int = Query(default=20, ge=5, le=60),
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    snap_q = db.query(OccupancySnapshot)
    if cam_ids is not None:
        snap_q = snap_q.filter(OccupancySnapshot.camera_id.in_(cam_ids)) if cam_ids else snap_q.filter(False)
    snaps = snap_q.order_by(OccupancySnapshot.captured_at.desc()).limit(20).all()
    snaps = list(reversed(snaps))
    live = get_live_telemetry(db, camera_ids=cam_ids)
    current = live["venue"]["total_occupancy"]

    if len(snaps) < 3:
        return {
            "horizon_min": horizon_min,
            "current_occupancy": current,
            "predicted_occupancy": current,
            "confidence": 0.45,
            "trend": "stable",
        }

    ys = [s.occupancy for s in snaps]
    n = len(ys)
    xs = list(range(n))
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs) or 1.0
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / denom
    steps_ahead = max(1, horizon_min // 5)
    pred = max(0, round(ys[-1] + slope * steps_ahead))
    trend = "rising" if slope > 0.25 else "falling" if slope < -0.25 else "stable"
    confidence = round(min(0.92, 0.55 + 0.02 * n), 2)
    return {
        "horizon_min": horizon_min,
        "current_occupancy": current,
        "predicted_occupancy": pred,
        "confidence": confidence,
        "trend": trend,
    }


@router.get("/analytics/evacuation")
def evacuation_suggestions(
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    live = get_live_telemetry(db, camera_ids=cam_ids)
    zm_map = {z["zone_id"]: z for z in live["zones"]}
    zq = db.query(Zone).filter(Zone.zone_type.in_(["entry_exit", "normal"]), Zone.active.is_(True))
    if cam_ids is not None:
        zq = zq.filter(Zone.camera_id.in_(cam_ids)) if cam_ids else zq.filter(False)
    exits = zq.all()

    ranked = []
    for z in exits:
        zm = zm_map.get(z.id)
        occ = zm["occupancy"] if zm else 0
        density = zm["density_sqm"] if zm and zm["density_sqm"] is not None else round(occ / max(1.0, z.area_sqm), 3)
        ranked.append(
            {
                "zone_id": z.id,
                "name": z.name,
                "zone_type": z.zone_type,
                "occupancy": occ,
                "density_sqm": density,
                "recommended": False,
            }
        )
    ranked.sort(key=lambda r: (r["density_sqm"], r["occupancy"]))
    if ranked:
        ranked[0]["recommended"] = True
    return {"exits": ranked}


@router.get("/exports/{fmt}")
def export_report(
    fmt: str,
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    fmt = fmt.lower()
    iq = db.query(Incident)
    if venue_id:
        from .rbac import assert_venue_access
        assert_venue_access(db, admin, venue_id)
        iq = iq.filter(Incident.venue_id == venue_id)
    else:
        allowed_venues = get_authorized_venue_ids(db, admin)
        if allowed_venues is not None:
            iq = iq.filter(Incident.venue_id.in_(allowed_venues)) if allowed_venues else iq.filter(False)
    incidents = iq.order_by(Incident.created_at.desc()).limit(200).all()
    if fmt == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Code", "Title", "Type", "Severity", "Status", "Created At"])
        for i in incidents:
            writer.writerow([i.code, i.title, i.incident_type, i.severity, i.status, i.created_at.isoformat() if i.created_at else ""])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="crowdsafety-export.csv"'},
        )
    if fmt == "pdf":
        lines = [f"Total Incidents: {len(incidents)}", ""]
        for i in incidents[:40]:
            lines.append(f"{i.code} | {i.severity.upper()} | {i.status} | {i.title}")
        pdf_bytes = build_text_pdf("CrowdSafety Analytics & Incident Export", lines)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": 'attachment; filename="crowdsafety-export.pdf"'},
        )
    raise HTTPException(status_code=400, detail="Unsupported export format. Use csv or pdf.")


@router.get("/analytics/flow")
def analytics_flow(
    window_hours: int = Query(default=6, ge=1, le=168),
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Return live per-zone crowd flow intelligence and historical movement snapshots."""
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    live = get_live_telemetry(db, camera_ids=cam_ids)
    cutoff = datetime.now(timezone.utc) - timedelta(hours=window_hours)
    snap_q = db.query(OccupancySnapshot).filter(OccupancySnapshot.captured_at >= cutoff)
    if cam_ids is not None:
        snap_q = snap_q.filter(OccupancySnapshot.camera_id.in_(cam_ids)) if cam_ids else snap_q.filter(False)
    snaps = snap_q.order_by(OccupancySnapshot.captured_at.asc()).limit(300).all()
    history = [
        {
            "timestamp": s.captured_at.isoformat() if s.captured_at else "",
            "camera_id": s.camera_id,
            "zone_id": s.zone_id,
            "occupancy": s.occupancy,
            "avg_speed": s.avg_speed,
            "entries": s.entries_count,
            "exits": s.exits_count,
        }
        for s in snaps
    ]
    return {
        "window_hours": window_hours,
        "zones": live.get("zones", []),
        "history": history,
    }
