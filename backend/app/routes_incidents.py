"""Incident management: lifecycle, deduplication, assignment, escalation, stats, notes, and PDF report."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .config import get_settings
from .db import get_db
from .models import AdminAccount, Alert, Camera, CameraGroup, Incident, IncidentEvent
from .pdf_report import build_text_pdf
from .routes_auth import get_current_admin

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])

VALID_TRANSITIONS: dict[str, set[str]] = {
    "created": {"acknowledged", "assigned", "closed"},
    "acknowledged": {"assigned", "in_progress", "resolved"},
    "assigned": {"in_progress", "resolved"},
    "in_progress": {"resolved"},
    "resolved": {"closed", "in_progress"},
    "closed": set(),
}


class IncidentCreate(BaseModel):
    title: str = Field(min_length=3, max_length=160)
    incident_type: str = Field(default="overcrowding", max_length=32)
    severity: str = Field(default="warning", pattern="^(info|warning|critical)$")
    summary: str = Field(default="", max_length=2000)
    venue_id: str | None = None
    camera_id: str | None = None
    zone_id: str | None = None
    atzri_score: float | None = Field(default=None, ge=0.0, le=100.0)
    contributing_factors: list[str] = Field(default_factory=list)
    signal_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    signal_freshness: str = Field(default="unknown", max_length=32)


class IncidentTransition(BaseModel):
    to_status: str = Field(pattern="^(acknowledged|assigned|in_progress|resolved|closed)$")
    note: str = Field(default="", max_length=1000)
    expected_version: int | None = None


class IncidentAssign(BaseModel):
    assigned_to: str = Field(min_length=1, max_length=120)
    note: str = Field(default="", max_length=1000)
    expected_version: int | None = None


class IncidentAcknowledge(BaseModel):
    note: str = Field(default="Incident acknowledged", max_length=1000)
    expected_version: int | None = None


class IncidentEscalate(BaseModel):
    note: str = Field(default="", max_length=1000)
    reason: str = Field(default="", max_length=1000)
    expected_version: int | None = None


class IncidentResolve(BaseModel):
    resolution_summary: str = Field(min_length=2, max_length=2000)
    expected_version: int | None = None


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _resolve_venue_for_camera(db: Session, camera_id: str | None) -> str | None:
    if not camera_id:
        return None
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if cam and cam.group_id:
        grp = db.query(CameraGroup).filter(CameraGroup.id == cam.group_id).first()
        if grp and grp.venue_id:
            return grp.venue_id
    return None


def _enforce_venue_access(admin: AdminAccount, inc: Incident) -> None:
    scoped_venue = getattr(admin, "venue_id", None)
    if scoped_venue and inc.venue_id and inc.venue_id != scoped_venue:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-venue incident access denied")


def _check_version(inc: Incident, expected_version: int | None) -> None:
    if expected_version is not None and inc.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Concurrent update conflict (expected version {expected_version}, current {inc.version})",
        )


def _serialize_event(ev: IncidentEvent) -> dict:
    return {
        "id": ev.id,
        "event_type": ev.event_type,
        "actor_label": ev.actor_label,
        "note": ev.note,
        "attachment_key": ev.attachment_key,
        "created_at": ev.created_at.isoformat() if ev.created_at else None,
    }


def _serialize_incident(inc: Incident, include_events: bool = False) -> dict:
    data = {
        "id": inc.id,
        "code": inc.code,
        "alert_id": inc.alert_id,
        "venue_id": inc.venue_id,
        "camera_id": inc.camera_id,
        "zone_id": inc.zone_id,
        "title": inc.title,
        "incident_type": inc.incident_type,
        "severity": inc.severity,
        "status": inc.status,
        "summary": inc.summary,
        "atzri_score": inc.atzri_score,
        "contributing_factors": inc.contributing_factors or [],
        "signal_confidence": inc.signal_confidence,
        "signal_freshness": inc.signal_freshness or "unknown",
        "assigned_to": inc.assigned_to or "",
        "escalation_level": int(inc.escalation_level or 0),
        "resolution_summary": inc.resolution_summary or "",
        "version": int(inc.version or 1),
        "created_at": inc.created_at.isoformat() if inc.created_at else None,
        "updated_at": inc.updated_at.isoformat() if inc.updated_at else None,
        "acknowledged_at": inc.acknowledged_at.isoformat() if inc.acknowledged_at else None,
        "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
        "closed_at": inc.closed_at.isoformat() if inc.closed_at else None,
    }
    if include_events:
        data["events"] = [_serialize_event(e) for e in sorted(inc.events, key=lambda x: x.created_at)]
    return data


def create_or_correlate_incident_from_alert(
    db: Session,
    alert: Alert,
    *,
    actor: str = "system",
    atzri_score: float | None = None,
    contributing_factors: list[str] | None = None,
    signal_confidence: float | None = None,
    signal_freshness: str = "live",
) -> tuple[Incident, bool]:
    """Create an incident from a qualifying alert, or correlate into an active matching incident."""
    q = db.query(Incident).filter(
        Incident.incident_type == alert.alert_type,
        Incident.status.notin_(["resolved", "closed"]),
    )
    if alert.zone_id:
        q = q.filter(Incident.zone_id == alert.zone_id)
    elif alert.camera_id:
        q = q.filter(Incident.camera_id == alert.camera_id)
    else:
        q = q.filter(Incident.alert_id == alert.id)

    existing = q.order_by(Incident.created_at.desc()).first()
    if existing is not None:
        if atzri_score is not None:
            existing.atzri_score = max(existing.atzri_score or 0.0, atzri_score)
        if contributing_factors:
            existing.contributing_factors = contributing_factors
        if signal_confidence is not None:
            existing.signal_confidence = signal_confidence
        existing.signal_freshness = signal_freshness
        if alert.severity == "critical" and existing.severity != "critical":
            existing.severity = "critical"
        existing.version = int(existing.version or 1) + 1
        existing.updated_at = datetime.now(timezone.utc)
        db.add(
            IncidentEvent(
                incident_id=existing.id,
                event_type="correlated",
                actor_label=actor,
                note=f"Correlated alert {alert.alert_type} (measured={alert.measured_value})",
            )
        )
        db.commit()
        db.refresh(existing)
        return existing, False

    venue_id = _resolve_venue_for_camera(db, alert.camera_id)
    code = f"INC-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    inc = Incident(
        code=code,
        alert_id=alert.id,
        venue_id=venue_id,
        camera_id=alert.camera_id,
        zone_id=alert.zone_id,
        title=f"{alert.alert_type.replace('_', ' ').title()} incident",
        incident_type=alert.alert_type,
        severity=alert.severity,
        status="created",
        summary=alert.explanation,
        atzri_score=atzri_score,
        contributing_factors=contributing_factors or [],
        signal_confidence=signal_confidence,
        signal_freshness=signal_freshness,
    )
    db.add(inc)
    db.flush()
    db.add(
        IncidentEvent(
            incident_id=inc.id,
            event_type="created",
            actor_label=actor,
            note=f"Created from alert {alert.id}",
        )
    )
    db.commit()
    db.refresh(inc)
    return inc, True


@router.get("")
def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = None,
    category: str | None = None,
    venue_id: str | None = None,
    zone_id: str | None = None,
    assigned_to: str | None = None,
    q: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(Incident)
    scoped_venue = getattr(admin, "venue_id", None)
    if scoped_venue and venue_id and venue_id != scoped_venue:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-venue incident access denied")
    if scoped_venue:
        query = query.filter(Incident.venue_id == scoped_venue)
    elif venue_id:
        query = query.filter(Incident.venue_id == venue_id)
    if status_filter:
        query = query.filter(Incident.status == status_filter)
    if severity:
        query = query.filter(Incident.severity == severity)
    if category:
        query = query.filter(Incident.incident_type == category)
    if zone_id:
        query = query.filter(Incident.zone_id == zone_id)
    if assigned_to:
        query = query.filter(Incident.assigned_to == assigned_to)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            (Incident.title.ilike(like))
            | (Incident.code.ilike(like))
            | (Incident.summary.ilike(like))
        )
    rows = query.order_by(Incident.created_at.desc()).limit(200).all()
    return {"items": [_serialize_incident(i) for i in rows]}


@router.get("/stats")
def incident_stats(
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(Incident)
    scoped_venue = getattr(admin, "venue_id", None)
    if scoped_venue and venue_id and venue_id != scoped_venue:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-venue incident access denied")
    if scoped_venue:
        query = query.filter(Incident.venue_id == scoped_venue)
    elif venue_id:
        query = query.filter(Incident.venue_id == venue_id)
    rows = query.all()

    by_status: dict[str, int] = {}
    by_severity: dict[str, int] = {}
    by_category: dict[str, int] = {}
    mtta_vals: list[float] = []
    mttr_vals: list[float] = []
    escalated_count = 0

    for inc in rows:
        by_status[inc.status] = by_status.get(inc.status, 0) + 1
        by_severity[inc.severity] = by_severity.get(inc.severity, 0) + 1
        by_category[inc.incident_type] = by_category.get(inc.incident_type, 0) + 1
        if (inc.escalation_level or 0) > 0:
            escalated_count += 1
        c_at = _aware(inc.created_at)
        a_at = _aware(inc.acknowledged_at)
        r_at = _aware(inc.resolved_at)
        if c_at and a_at:
            mtta_vals.append(max(0.0, (a_at - c_at).total_seconds()))
        if c_at and r_at:
            mttr_vals.append(max(0.0, (r_at - c_at).total_seconds()))

    open_count = sum(v for k, v in by_status.items() if k not in ("resolved", "closed"))
    return {
        "total": len(rows),
        "open": open_count,
        "escalated": escalated_count,
        "by_status": by_status,
        "by_severity": by_severity,
        "by_category": by_category,
        "avg_mtta_sec": round(sum(mtta_vals) / len(mtta_vals), 1) if mtta_vals else None,
        "avg_mttr_sec": round(sum(mttr_vals) / len(mttr_vals), 1) if mttr_vals else None,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_incident(
    body: IncidentCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    if getattr(admin, "role", "operator") == "responder":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Responders cannot create incidents")

    venue_id = getattr(admin, "venue_id", None) or body.venue_id or _resolve_venue_for_camera(db, body.camera_id)

    # Prevent duplicate active incident for the same zone + category
    if body.zone_id:
        dup = (
            db.query(Incident)
            .filter(
                Incident.zone_id == body.zone_id,
                Incident.incident_type == body.incident_type,
                Incident.status.notin_(["resolved", "closed"]),
            )
            .first()
        )
        if dup:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Active incident {dup.code} already exists for this zone and category",
            )

    code = f"INC-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    inc = Incident(
        code=code,
        title=body.title.strip(),
        incident_type=body.incident_type,
        severity=body.severity,
        summary=body.summary.strip(),
        venue_id=venue_id,
        camera_id=body.camera_id,
        zone_id=body.zone_id,
        atzri_score=body.atzri_score,
        contributing_factors=body.contributing_factors,
        signal_confidence=body.signal_confidence,
        signal_freshness=body.signal_freshness,
        status="created",
    )
    db.add(inc)
    db.flush()
    db.add(IncidentEvent(incident_id=inc.id, event_type="created", actor_label=admin.username, note="Manual incident created"))
    db.commit()
    db.refresh(inc)
    record_audit(db, actor=admin.username, action="incident.created", target_type="incident", target_id=inc.id, ip_address=request.client.host if request.client else "")
    return _serialize_incident(inc, include_events=True)


@router.get("/{incident_id}")
def get_incident(
    incident_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(admin, inc)
    return _serialize_incident(inc, include_events=True)


@router.post("/{incident_id}/transition")
def transition_incident(
    incident_id: str,
    body: IncidentTransition,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(admin, inc)
    _check_version(inc, body.expected_version)

    if body.to_status == "closed" and getattr(admin, "role", "operator") == "responder":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Responders cannot close incidents")

    allowed = VALID_TRANSITIONS.get(inc.status, set())
    if body.to_status not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid transition '{inc.status}' -> '{body.to_status}'. Allowed: {sorted(allowed)}",
        )

    now = datetime.now(timezone.utc)
    inc.status = body.to_status
    inc.version = int(inc.version or 1) + 1
    inc.updated_at = now
    if body.to_status == "acknowledged" and not inc.acknowledged_at:
        inc.acknowledged_at = now
    elif body.to_status == "resolved":
        inc.resolved_at = now
    elif body.to_status == "closed":
        inc.closed_at = now

    db.add(
        IncidentEvent(
            incident_id=inc.id,
            event_type=f"status.{body.to_status}",
            actor_label=admin.username,
            note=body.note.strip() or f"Transitioned to {body.to_status}",
        )
    )
    db.commit()
    db.refresh(inc)
    record_audit(db, actor=admin.username, action=f"incident.{body.to_status}", target_type="incident", target_id=inc.id, ip_address=request.client.host if request.client else "")
    return _serialize_incident(inc, include_events=True)


@router.post("/{incident_id}/acknowledge")
def acknowledge_incident(
    incident_id: str,
    request: Request,
    body: IncidentAcknowledge | None = None,
    expected_version: int | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    eff_note = (body.note if body else "Incident acknowledged") or "Incident acknowledged"
    eff_ver = body.expected_version if (body and body.expected_version is not None) else expected_version
    return transition_incident(
        incident_id,
        IncidentTransition(to_status="acknowledged", note=eff_note, expected_version=eff_ver),
        request,
        admin,
        db,
    )


@router.post("/{incident_id}/assign")
def assign_incident(
    incident_id: str,
    body: IncidentAssign,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(admin, inc)
    _check_version(inc, body.expected_version)
    if inc.status in ("resolved", "closed"):
        raise HTTPException(status_code=422, detail=f"Cannot assign incident in '{inc.status}' state")

    now = datetime.now(timezone.utc)
    inc.assigned_to = body.assigned_to.strip()
    if inc.status in ("created", "acknowledged"):
        if not inc.acknowledged_at:
            inc.acknowledged_at = now
        inc.status = "assigned"
    inc.version = int(inc.version or 1) + 1
    inc.updated_at = now

    db.add(
        IncidentEvent(
            incident_id=inc.id,
            event_type="assigned",
            actor_label=admin.username,
            note=body.note.strip() or f"Assigned to {inc.assigned_to}",
        )
    )
    db.commit()
    db.refresh(inc)
    record_audit(
        db,
        actor=admin.username,
        action="incident.assigned",
        target_type="incident",
        target_id=inc.id,
        details={"assigned_to": inc.assigned_to},
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_incident(inc, include_events=True)


@router.post("/{incident_id}/escalate")
def escalate_incident(
    incident_id: str,
    body: IncidentEscalate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(admin, inc)
    _check_version(inc, body.expected_version)
    if inc.status in ("resolved", "closed"):
        raise HTTPException(status_code=422, detail=f"Cannot escalate incident in '{inc.status}' state")

    inc.escalation_level = int(inc.escalation_level or 0) + 1
    if inc.severity == "info":
        inc.severity = "warning"
    elif inc.severity == "warning":
        inc.severity = "critical"
    inc.version = int(inc.version or 1) + 1
    inc.updated_at = datetime.now(timezone.utc)

    db.add(
        IncidentEvent(
            incident_id=inc.id,
            event_type="escalated",
            actor_label=admin.username,
            note=body.note.strip() or body.reason.strip() or f"Escalated to level {inc.escalation_level} ({inc.severity})",
        )
    )
    db.commit()
    db.refresh(inc)
    record_audit(
        db,
        actor=admin.username,
        action="incident.escalated",
        target_type="incident",
        target_id=inc.id,
        details={"escalation_level": inc.escalation_level, "severity": inc.severity},
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_incident(inc, include_events=True)


@router.post("/{incident_id}/resolve")
def resolve_incident(
    incident_id: str,
    body: IncidentResolve,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(admin, inc)
    _check_version(inc, body.expected_version)
    if "resolved" not in VALID_TRANSITIONS.get(inc.status, set()):
        raise HTTPException(
            status_code=422,
            detail=f"Invalid transition '{inc.status}' -> 'resolved'",
        )

    now = datetime.now(timezone.utc)
    inc.status = "resolved"
    inc.resolved_at = now
    inc.resolution_summary = body.resolution_summary.strip()
    inc.version = int(inc.version or 1) + 1
    inc.updated_at = now

    db.add(
        IncidentEvent(
            incident_id=inc.id,
            event_type="status.resolved",
            actor_label=admin.username,
            note=inc.resolution_summary,
        )
    )
    db.commit()
    db.refresh(inc)
    record_audit(
        db,
        actor=admin.username,
        action="incident.resolved",
        target_type="incident",
        target_id=inc.id,
        details={"resolution_summary": inc.resolution_summary},
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_incident(inc, include_events=True)


@router.post("/{incident_id}/notes", status_code=status.HTTP_201_CREATED)
def add_incident_note(
    incident_id: str,
    note: str = Form(default=""),
    file: UploadFile | None = File(default=None),
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(admin, inc)

    attachment_key = ""
    if file is not None and file.filename:
        ext = Path(file.filename).suffix.lower()
        # Privacy enforcement: only non-frame text/PDF documents allowed on incidents
        if ext not in {".pdf", ".txt"}:
            raise HTTPException(status_code=400, detail="Only .txt and .pdf notes allowed (no video or image frames)")
        att_dir = Path(get_settings().media_dir) / "attachments"
        att_dir.mkdir(parents=True, exist_ok=True)
        name = f"{uuid.uuid4().hex[:12]}{ext}"
        data = file.file.read(10 * 1024 * 1024 + 1)
        if len(data) > 10 * 1024 * 1024:
            raise HTTPException(status_code=413, detail="Attachment exceeds 10 MB limit")
        (att_dir / name).write_bytes(data)
        attachment_key = f"attachments/{name}"

    ev = IncidentEvent(
        incident_id=inc.id,
        event_type="note",
        actor_label=admin.username,
        note=note.strip(),
        attachment_key=attachment_key,
    )
    inc.updated_at = datetime.now(timezone.utc)
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return _serialize_event(ev)


@router.get("/{incident_id}/report.pdf")
def incident_pdf_report(
    incident_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(admin, inc)

    c_at = _aware(inc.created_at)
    a_at = _aware(inc.acknowledged_at)
    r_at = _aware(inc.resolved_at)
    mtta = f"{int((a_at - c_at).total_seconds())}s" if (c_at and a_at) else "N/A"
    mttr = f"{int((r_at - c_at).total_seconds())}s" if (c_at and r_at) else "N/A"

    lines = [
        f"Code: {inc.code}",
        f"Title: {inc.title}",
        f"Type: {inc.incident_type}   Severity: {inc.severity.upper()}   Status: {inc.status}",
        f"Assigned To: {inc.assigned_to or 'Unassigned'}   Escalation Level: {inc.escalation_level}",
        f"ATZRI Score: {inc.atzri_score if inc.atzri_score is not None else 'N/A'}   Confidence: {inc.signal_confidence if inc.signal_confidence is not None else 'N/A'}",
        f"Created: {inc.created_at.isoformat() if inc.created_at else ''}",
        f"MTTA (Mean Time to Acknowledge): {mtta}",
        f"MTTR (Mean Time to Resolve): {mttr}",
        f"Summary: {inc.summary}",
        f"Resolution: {inc.resolution_summary or 'Pending'}",
        "",
        "Timeline:",
    ]
    for ev in sorted(inc.events, key=lambda x: x.created_at):
        ts = ev.created_at.strftime("%Y-%m-%d %H:%M:%S UTC") if ev.created_at else ""
        lines.append(f"  - [{ts}] {ev.event_type} by {ev.actor_label}: {ev.note}")

    pdf_bytes = build_text_pdf(f"Incident Report - {inc.code}", lines)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inc.code}.pdf"'},
    )
