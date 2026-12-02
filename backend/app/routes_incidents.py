"""Incident management: CRUD, strict lifecycle transitions, notes/attachments, and PDF report."""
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
from .models import AdminAccount, Incident, IncidentEvent
from .pdf_report import build_text_pdf
from .routes_auth import get_current_admin

router = APIRouter(prefix="/api/v1/incidents", tags=["incidents"])

VALID_TRANSITIONS: dict[str, set[str]] = {
    "created": {"acknowledged", "closed"},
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
    camera_id: str | None = None
    zone_id: str | None = None


class IncidentTransition(BaseModel):
    to_status: str = Field(pattern="^(acknowledged|assigned|in_progress|resolved|closed)$")
    note: str = Field(default="", max_length=1000)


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
        "camera_id": inc.camera_id,
        "zone_id": inc.zone_id,
        "title": inc.title,
        "incident_type": inc.incident_type,
        "severity": inc.severity,
        "status": inc.status,
        "summary": inc.summary,
        "created_at": inc.created_at.isoformat() if inc.created_at else None,
        "acknowledged_at": inc.acknowledged_at.isoformat() if inc.acknowledged_at else None,
        "resolved_at": inc.resolved_at.isoformat() if inc.resolved_at else None,
        "closed_at": inc.closed_at.isoformat() if inc.closed_at else None,
    }
    if include_events:
        data["events"] = [_serialize_event(e) for e in sorted(inc.events, key=lambda x: x.created_at)]
    return data


@router.get("")
def list_incidents(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = None,
    q: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(Incident)
    if status_filter:
        query = query.filter(Incident.status == status_filter)
    if severity:
        query = query.filter(Incident.severity == severity)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter((Incident.title.ilike(like)) | (Incident.code.ilike(like)))
    rows = query.order_by(Incident.created_at.desc()).limit(200).all()
    return {"items": [_serialize_incident(i) for i in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_incident(
    body: IncidentCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    code = f"INC-{datetime.now(timezone.utc).strftime('%y%m%d')}-{uuid.uuid4().hex[:4].upper()}"
    inc = Incident(
        code=code,
        title=body.title.strip(),
        incident_type=body.incident_type,
        severity=body.severity,
        summary=body.summary.strip(),
        camera_id=body.camera_id,
        zone_id=body.zone_id,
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
    allowed = VALID_TRANSITIONS.get(inc.status, set())
    if body.to_status not in allowed:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid transition '{inc.status}' -> '{body.to_status}'. Allowed: {sorted(allowed)}",
        )

    now = datetime.now(timezone.utc)
    inc.status = body.to_status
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

    attachment_key = ""
    if file is not None and file.filename:
        ext = Path(file.filename).suffix.lower()
        if ext not in {".jpg", ".jpeg", ".png", ".pdf", ".txt"}:
            raise HTTPException(status_code=400, detail="Unsupported attachment format")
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

    def _aware(dt: datetime | None) -> datetime | None:
        if dt is None:
            return None
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)

    c_at = _aware(inc.created_at)
    a_at = _aware(inc.acknowledged_at)
    r_at = _aware(inc.resolved_at)
    mtta = f"{int((a_at - c_at).total_seconds())}s" if (c_at and a_at) else "N/A"
    mttr = f"{int((r_at - c_at).total_seconds())}s" if (c_at and r_at) else "N/A"

    lines = [
        f"Code: {inc.code}",
        f"Title: {inc.title}",
        f"Type: {inc.incident_type}   Severity: {inc.severity.upper()}   Status: {inc.status}",
        f"Created: {inc.created_at.isoformat() if inc.created_at else ''}",
        f"MTTA (Mean Time to Acknowledge): {mtta}",
        f"MTTR (Mean Time to Resolve): {mttr}",
        f"Summary: {inc.summary}",
        "",
        "Timeline:",
    ]
    for ev in sorted(inc.events, key=lambda x: x.created_at):
        ts = ev.created_at.strftime("%Y-%m-%d %H:%M:%S UTC") if ev.created_at else ""
        lines.append(f"  - [{ts}] {ev.actor_label} ({ev.event_type}): {ev.note}")

    pdf_bytes = build_text_pdf(f"CrowdSafety Post-Incident Report - {inc.code}", lines)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{inc.code}.pdf"'},
    )
