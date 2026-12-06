"""Phase 3.2: Intelligent Emergency Response Playbook Engine APIs."""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .db import get_db
from .models import (
    AdminAccount,
    Incident,
    IncidentEvent,
    PlaybookActionExecution,
    PlaybookApproval,
    PlaybookAuditEvent,
    PlaybookExecution,
    PlaybookStep,
    PlaybookVersion,
    Responder,
    ResponsePlaybook,
)
from .notifications import send_email, send_telegram, send_twilio_sms
from .playbook_templates import ensure_default_playbooks
from .rbac import assert_venue_access, get_authorized_venue_ids
from .routes_auth import get_current_admin

logger = logging.getLogger("crowdsafety.playbooks")
router = APIRouter(prefix="/api/v1", tags=["playbooks"])

VALID_ACTION_TRANSITIONS: dict[str, set[str]] = {
    "pending": {"in_progress", "blocked", "skipped"},
    "in_progress": {"completed", "blocked", "skipped"},
    "blocked": {"in_progress", "skipped"},
    "completed": set(),
    "skipped": set(),
}


class PlaybookStepInput(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    instruction: str = Field(default="", max_length=2000)
    responsible_role: str = Field(default="operator", pattern="^(operator|supervisor|security|medical|technical)$")
    requires_approval: bool = False
    estimated_minutes: int = Field(default=5, ge=1, le=240)
    is_advisory: bool = True


class PlaybookCreate(BaseModel):
    code: str | None = Field(default=None, max_length=48)
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=2000)
    incident_category: str = Field(min_length=2, max_length=48)
    severity: str = Field(default="all", pattern="^(info|warning|critical|all)$")
    venue_id: str | None = None
    escalation_minutes: int = Field(default=5, ge=1, le=120)
    reminder_minutes: int = Field(default=3, ge=1, le=60)
    escalation_conditions: dict = Field(default_factory=dict)
    notes: str = Field(default="Initial version", max_length=500)
    steps: list[PlaybookStepInput] = Field(min_length=1, max_length=30)


class PlaybookUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=2000)
    incident_category: str | None = Field(default=None, min_length=2, max_length=48)
    severity: str | None = Field(default=None, pattern="^(info|warning|critical|all)$")
    escalation_minutes: int | None = Field(default=None, ge=1, le=120)
    reminder_minutes: int | None = Field(default=None, ge=1, le=60)
    escalation_conditions: dict | None = None
    notes: str = Field(default="Updated playbook version", max_length=500)
    steps: list[PlaybookStepInput] | None = Field(default=None, min_length=1, max_length=30)


class ExecutionStartBody(BaseModel):
    playbook_id: str | None = None


class ActionUpdateBody(BaseModel):
    status: str = Field(pattern="^(in_progress|completed|blocked|skipped)$")
    reason: str = Field(default="", max_length=1000)
    assigned_user: str | None = Field(default=None, max_length=120)
    expected_version: int | None = None


class ActionApprovalBody(BaseModel):
    decision: str = Field(pattern="^(approved|rejected)$")
    comment: str = Field(default="", max_length=1000)
    expected_version: int | None = None


class ExecutionEscalateBody(BaseModel):
    reason: str = Field(default="Escalated by operator", max_length=1000)
    notify_team: str = Field(default="security", pattern="^(security|medical|fire|police|all)$")
    expected_version: int | None = None


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _enforce_venue_access(db: Session, admin: AdminAccount, venue_id: str | None, *, allow_platform_default: bool = True) -> None:
    if venue_id is None and allow_platform_default:
        return
    if venue_id:
        assert_venue_access(db, admin, venue_id)


def _forbid_responder(admin: AdminAccount) -> None:
    if getattr(admin, "role", "admin") == "responder":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Responders cannot modify playbooks or executions")


def _check_exec_version(exe: PlaybookExecution, expected_version: int | None) -> None:
    if expected_version is not None and exe.version != expected_version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Concurrent playbook execution conflict (expected v{expected_version}, current v{exe.version})",
        )


def _serialize_step(s: PlaybookStep) -> dict:
    return {
        "id": s.id,
        "step_order": s.step_order,
        "title": s.title,
        "instruction": s.instruction,
        "responsible_role": s.responsible_role,
        "requires_approval": bool(s.requires_approval),
        "estimated_minutes": int(s.estimated_minutes or 5),
        "is_advisory": bool(s.is_advisory),
    }


def _serialize_playbook(pb: ResponsePlaybook, include_versions: bool = False) -> dict:
    latest_ver = max(pb.versions, key=lambda v: v.version_number) if pb.versions else None
    data = {
        "id": pb.id,
        "code": pb.code,
        "name": pb.name,
        "description": pb.description,
        "incident_category": pb.incident_category,
        "severity": pb.severity,
        "venue_id": pb.venue_id,
        "is_default_template": bool(pb.is_default_template),
        "is_active": bool(pb.is_active),
        "active_version": int(pb.active_version or 1),
        "escalation_minutes": int(pb.escalation_minutes or 5),
        "reminder_minutes": int(pb.reminder_minutes or 3),
        "created_by": pb.created_by,
        "created_at": pb.created_at.isoformat() if pb.created_at else None,
        "updated_at": pb.updated_at.isoformat() if pb.updated_at else None,
        "steps": [_serialize_step(s) for s in sorted(latest_ver.steps, key=lambda x: x.step_order)] if latest_ver else [],
    }
    if include_versions:
        data["versions"] = [
            {
                "id": v.id,
                "version_number": v.version_number,
                "notes": v.notes,
                "escalation_conditions": v.escalation_conditions or {},
                "created_by": v.created_by,
                "created_at": v.created_at.isoformat() if v.created_at else None,
                "steps": [_serialize_step(s) for s in sorted(v.steps, key=lambda x: x.step_order)],
            }
            for v in sorted(pb.versions, key=lambda x: x.version_number, reverse=True)
        ]
    return data


def _serialize_execution(db: Session, exe: PlaybookExecution) -> dict:
    pb = db.query(ResponsePlaybook).filter(ResponsePlaybook.id == exe.playbook_id).first()
    actions = sorted(exe.actions, key=lambda a: a.step_order)
    done_count = sum(1 for a in actions if a.status in ("completed", "skipped"))
    total_count = len(actions)
    progress_pct = round((done_count / total_count) * 100, 1) if total_count else 0.0

    return {
        "id": exe.id,
        "incident_id": exe.incident_id,
        "playbook_id": exe.playbook_id,
        "playbook_code": pb.code if pb else "",
        "playbook_name": pb.name if pb else "",
        "version_id": exe.version_id,
        "venue_id": exe.venue_id,
        "status": exe.status,
        "initiated_by": exe.initiated_by,
        "escalation_level": int(exe.escalation_level or 0),
        "version": int(exe.version or 1),
        "progress_pct": progress_pct,
        "last_notified_at": exe.last_notified_at.isoformat() if exe.last_notified_at else None,
        "initiated_at": exe.initiated_at.isoformat() if exe.initiated_at else None,
        "completed_at": exe.completed_at.isoformat() if exe.completed_at else None,
        "actions": [
            {
                "id": a.id,
                "step_id": a.step_id,
                "step_order": a.step_order,
                "title": a.title,
                "instruction": a.instruction,
                "responsible_role": a.responsible_role,
                "requires_approval": bool(a.requires_approval),
                "status": a.status,
                "assigned_user": a.assigned_user or "",
                "reason": a.reason or "",
                "acknowledged_by": a.acknowledged_by or "",
                "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
                "started_at": a.started_at.isoformat() if a.started_at else None,
                "completed_at": a.completed_at.isoformat() if a.completed_at else None,
                "approval_status": a.approval_status,
                "approvals": [
                    {
                        "id": ap.id,
                        "decision": ap.decision,
                        "decided_by": ap.decided_by,
                        "comment": ap.comment,
                        "decided_at": ap.decided_at.isoformat() if ap.decided_at else None,
                    }
                    for ap in sorted(a.approvals, key=lambda x: x.decided_at)
                ],
            }
            for a in actions
        ],
        "audit_events": [
            {
                "id": ev.id,
                "event_type": ev.event_type,
                "actor_label": ev.actor_label,
                "actor_role": ev.actor_role,
                "detail": ev.detail,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in sorted(exe.audit_events, key=lambda x: x.created_at)
        ],
    }


def _recommend_playbook_for_incident(db: Session, inc: Incident) -> ResponsePlaybook | None:
    ensure_default_playbooks(db)
    active = db.query(ResponsePlaybook).filter(ResponsePlaybook.is_active.is_(True)).all()
    if not active:
        return None

    def score(pb: ResponsePlaybook) -> tuple[int, int, int]:
        # Higher is better: (venue match, category match, severity match)
        v_score = 2 if (inc.venue_id and pb.venue_id == inc.venue_id) else (1 if pb.venue_id is None else -10)
        c_score = 2 if pb.incident_category == inc.incident_type else (1 if pb.incident_category == "all" else 0)
        s_score = 2 if pb.severity == inc.severity else (1 if pb.severity == "all" else 0)
        return (v_score, c_score, s_score)

    eligible = [pb for pb in active if pb.venue_id is None or pb.venue_id == inc.venue_id]
    if not eligible:
        return None
    best = max(eligible, key=score)
    _, c_score, _ = score(best)
    if c_score == 0:
        fallback = next((pb for pb in eligible if pb.code == "PB-CRITICAL-MULTI-ZONE"), eligible[0])
        return fallback
    return best


def _dispatch_escalation_notifications(db: Session, exe: PlaybookExecution, inc: Incident | None, message: str, notify_team: str = "security") -> list[dict]:
    """Safely notify available responders with retry fallback and no crashes if providers are unavailable."""
    q = db.query(Responder).filter(Responder.available.is_(True))
    if notify_team != "all":
        q = q.filter(Responder.team == notify_team)
    responders = q.limit(5).all()
    results = []
    for resp in responders:
        if resp.email:
            results.append(send_email(resp.email, f"CrowdGuard Escalation: {inc.code if inc else exe.incident_id}", message))
        if resp.telegram_chat_id:
            results.append(send_telegram(resp.telegram_chat_id, message))
        if resp.phone:
            results.append(send_twilio_sms(resp.phone, message))
    if not results:
        results.append({"channel": "in_app", "status": "logged"})
    return results


@router.get("/playbooks")
def list_playbooks(
    category: str | None = None,
    severity: str | None = None,
    venue_id: str | None = None,
    active_only: bool = False,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    ensure_default_playbooks(db)
    query = db.query(ResponsePlaybook)
    if venue_id:
        assert_venue_access(db, admin, venue_id)
        query = query.filter((ResponsePlaybook.venue_id == venue_id) | (ResponsePlaybook.venue_id.is_(None)))
    else:
        allowed_venues = get_authorized_venue_ids(db, admin)
        if allowed_venues is not None:
            if allowed_venues:
                query = query.filter((ResponsePlaybook.venue_id.in_(allowed_venues)) | (ResponsePlaybook.venue_id.is_(None)))
            else:
                query = query.filter(ResponsePlaybook.venue_id.is_(None))

    if category:
        query = query.filter(ResponsePlaybook.incident_category == category)
    if severity:
        query = query.filter(ResponsePlaybook.severity.in_([severity, "all"]))
    if active_only:
        query = query.filter(ResponsePlaybook.is_active.is_(True))

    rows = query.order_by(ResponsePlaybook.is_default_template.asc(), ResponsePlaybook.name.asc()).all()
    return {"items": [_serialize_playbook(pb) for pb in rows]}


@router.get("/playbooks/analytics")
def playbook_analytics(
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    q = db.query(PlaybookExecution)
    if venue_id:
        assert_venue_access(db, admin, venue_id)
        q = q.filter(PlaybookExecution.venue_id == venue_id)
    else:
        allowed_venues = get_authorized_venue_ids(db, admin)
        if allowed_venues is not None:
            q = q.filter(PlaybookExecution.venue_id.in_(allowed_venues)) if allowed_venues else q.filter(False)
    executions = q.all()

    init_secs: list[float] = []
    ack_secs: list[float] = []
    comp_secs: list[float] = []
    res_secs: list[float] = []
    pcts: list[float] = []
    blocked_total = 0
    skipped_total = 0
    escalated_execs = 0
    by_category: dict[str, dict] = {}
    by_venue: dict[str, dict] = {}

    for exe in executions:
        pb = db.query(ResponsePlaybook).filter(ResponsePlaybook.id == exe.playbook_id).first()
        inc = db.query(Incident).filter(Incident.id == exe.incident_id).first()
        cat = pb.incident_category if pb else "unknown"
        ven = exe.venue_id or "platform"

        by_category.setdefault(cat, {"executions": 0, "completed": 0, "escalated": 0})
        by_category[cat]["executions"] += 1
        by_venue.setdefault(ven, {"executions": 0, "completed": 0, "escalated": 0})
        by_venue[ven]["executions"] += 1

        if exe.status == "completed":
            by_category[cat]["completed"] += 1
            by_venue[ven]["completed"] += 1
        if (exe.escalation_level or 0) > 0 or exe.status == "escalated":
            escalated_execs += 1
            by_category[cat]["escalated"] += 1
            by_venue[ven]["escalated"] += 1

        if inc and inc.created_at and exe.initiated_at:
            init_secs.append(max(0.0, (_aware(exe.initiated_at) - _aware(inc.created_at)).total_seconds()))
        if inc and inc.created_at and inc.resolved_at:
            res_secs.append(max(0.0, (_aware(inc.resolved_at) - _aware(inc.created_at)).total_seconds()))

        actions = exe.actions
        done = 0
        for a in actions:
            if a.status == "blocked":
                blocked_total += 1
            elif a.status == "skipped":
                skipped_total += 1
                done += 1
            elif a.status == "completed":
                done += 1
            if a.acknowledged_at and exe.initiated_at:
                ack_secs.append(max(0.0, (_aware(a.acknowledged_at) - _aware(exe.initiated_at)).total_seconds()))
            if a.completed_at and (a.started_at or exe.initiated_at):
                ref = _aware(a.started_at or exe.initiated_at)
                comp_secs.append(max(0.0, (_aware(a.completed_at) - ref).total_seconds()))
        if actions:
            pcts.append((done / len(actions)) * 100.0)

    return {
        "total_executions": len(executions),
        "active_executions": sum(1 for e in executions if e.status == "active"),
        "completed_executions": sum(1 for e in executions if e.status == "completed"),
        "escalated_executions": escalated_execs,
        "avg_initiation_sec": round(sum(init_secs) / len(init_secs), 1) if init_secs else None,
        "avg_action_ack_sec": round(sum(ack_secs) / len(ack_secs), 1) if ack_secs else None,
        "avg_action_completion_sec": round(sum(comp_secs) / len(comp_secs), 1) if comp_secs else None,
        "avg_completion_pct": round(sum(pcts) / len(pcts), 1) if pcts else 0.0,
        "blocked_actions": blocked_total,
        "skipped_actions": skipped_total,
        "avg_incident_resolution_sec": round(sum(res_secs) / len(res_secs), 1) if res_secs else None,
        "by_category": by_category,
        "by_venue": by_venue,
    }


@router.get("/playbooks/{playbook_id}")
def get_playbook(
    playbook_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    pb = db.query(ResponsePlaybook).filter(ResponsePlaybook.id == playbook_id).first()
    if not pb:
        raise HTTPException(status_code=404, detail="Playbook not found")
    _enforce_venue_access(db, admin, pb.venue_id, allow_platform_default=True)
    return _serialize_playbook(pb, include_versions=True)


@router.post("/playbooks", status_code=status.HTTP_201_CREATED)
def create_playbook(
    body: PlaybookCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder(admin)
    target_venue = body.venue_id or getattr(admin, "venue_id", None)
    if target_venue:
        assert_venue_access(db, admin, target_venue)
    code = (body.code or f"PB-{uuid.uuid4().hex[:6].upper()}").strip().upper()
    if db.query(ResponsePlaybook).filter(ResponsePlaybook.code == code).first():
        raise HTTPException(status_code=409, detail=f"Playbook code '{code}' already exists")

    pb = ResponsePlaybook(
        code=code,
        name=body.name.strip(),
        description=body.description.strip(),
        incident_category=body.incident_category.strip(),
        severity=body.severity,
        venue_id=target_venue,
        is_default_template=False,
        is_active=True,
        active_version=1,
        escalation_minutes=body.escalation_minutes,
        reminder_minutes=body.reminder_minutes,
        created_by=admin.username,
    )
    db.add(pb)
    db.flush()

    ver = PlaybookVersion(
        playbook_id=pb.id,
        version_number=1,
        notes=body.notes.strip(),
        escalation_conditions=body.escalation_conditions or {"unacknowledged_after_sec": body.escalation_minutes * 60},
        created_by=admin.username,
    )
    db.add(ver)
    db.flush()

    for idx, st in enumerate(body.steps, start=1):
        db.add(
            PlaybookStep(
                version_id=ver.id,
                step_order=idx,
                title=st.title.strip(),
                instruction=st.instruction.strip(),
                responsible_role=st.responsible_role,
                requires_approval=st.requires_approval,
                estimated_minutes=st.estimated_minutes,
                is_advisory=st.is_advisory,
            )
        )

    db.add(
        PlaybookAuditEvent(
            playbook_id=pb.id,
            venue_id=pb.venue_id,
            event_type="playbook_created",
            actor_label=admin.username,
            actor_role=getattr(admin, "role", "admin"),
            detail=f"Created playbook {pb.code} v1 with {len(body.steps)} steps",
        )
    )
    db.commit()
    db.refresh(pb)
    record_audit(db, actor=admin.username, action="playbook.created", target_type="playbook", target_id=pb.id, ip_address=request.client.host if request.client else "")
    return _serialize_playbook(pb, include_versions=True)


@router.put("/playbooks/{playbook_id}")
def update_playbook(
    playbook_id: str,
    body: PlaybookUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder(admin)
    pb = db.query(ResponsePlaybook).filter(ResponsePlaybook.id == playbook_id).first()
    if not pb:
        raise HTTPException(status_code=404, detail="Playbook not found")
    _enforce_venue_access(db, admin, pb.venue_id, allow_platform_default=False if getattr(admin, "venue_id", None) else True)

    if body.name is not None:
        pb.name = body.name.strip()
    if body.description is not None:
        pb.description = body.description.strip()
    if body.incident_category is not None:
        pb.incident_category = body.incident_category.strip()
    if body.severity is not None:
        pb.severity = body.severity
    if body.escalation_minutes is not None:
        pb.escalation_minutes = body.escalation_minutes
    if body.reminder_minutes is not None:
        pb.reminder_minutes = body.reminder_minutes
    pb.updated_at = datetime.now(timezone.utc)

    if body.steps is not None:
        next_ver_num = int(pb.active_version or 1) + 1
        pb.active_version = next_ver_num
        ver = PlaybookVersion(
            playbook_id=pb.id,
            version_number=next_ver_num,
            notes=body.notes.strip(),
            escalation_conditions=body.escalation_conditions or {"unacknowledged_after_sec": pb.escalation_minutes * 60},
            created_by=admin.username,
        )
        db.add(ver)
        db.flush()
        for idx, st in enumerate(body.steps, start=1):
            db.add(
                PlaybookStep(
                    version_id=ver.id,
                    step_order=idx,
                    title=st.title.strip(),
                    instruction=st.instruction.strip(),
                    responsible_role=st.responsible_role,
                    requires_approval=st.requires_approval,
                    estimated_minutes=st.estimated_minutes,
                    is_advisory=st.is_advisory,
                )
            )

    db.add(
        PlaybookAuditEvent(
            playbook_id=pb.id,
            venue_id=pb.venue_id,
            event_type="playbook_updated",
            actor_label=admin.username,
            actor_role=getattr(admin, "role", "admin"),
            detail=f"Updated playbook {pb.code} (active version v{pb.active_version})",
        )
    )
    db.commit()
    db.refresh(pb)
    record_audit(db, actor=admin.username, action="playbook.updated", target_type="playbook", target_id=pb.id, ip_address=request.client.host if request.client else "")
    return _serialize_playbook(pb, include_versions=True)


@router.post("/playbooks/{playbook_id}/activate")
def activate_playbook(
    playbook_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder(admin)
    pb = db.query(ResponsePlaybook).filter(ResponsePlaybook.id == playbook_id).first()
    if not pb:
        raise HTTPException(status_code=404, detail="Playbook not found")
    _enforce_venue_access(db, admin, pb.venue_id, allow_platform_default=False if getattr(admin, "venue_id", None) else True)
    pb.is_active = True
    pb.updated_at = datetime.now(timezone.utc)
    db.add(PlaybookAuditEvent(playbook_id=pb.id, venue_id=pb.venue_id, event_type="playbook_activated", actor_label=admin.username, actor_role=getattr(admin, "role", "admin"), detail=f"Activated {pb.code}"))
    db.commit()
    db.refresh(pb)
    record_audit(db, actor=admin.username, action="playbook.activated", target_type="playbook", target_id=pb.id, ip_address=request.client.host if request.client else "")
    return _serialize_playbook(pb)


@router.post("/playbooks/{playbook_id}/deactivate")
def deactivate_playbook(
    playbook_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder(admin)
    pb = db.query(ResponsePlaybook).filter(ResponsePlaybook.id == playbook_id).first()
    if not pb:
        raise HTTPException(status_code=404, detail="Playbook not found")
    _enforce_venue_access(db, admin, pb.venue_id, allow_platform_default=False if getattr(admin, "venue_id", None) else True)
    pb.is_active = False
    pb.updated_at = datetime.now(timezone.utc)
    db.add(PlaybookAuditEvent(playbook_id=pb.id, venue_id=pb.venue_id, event_type="playbook_deactivated", actor_label=admin.username, actor_role=getattr(admin, "role", "admin"), detail=f"Deactivated {pb.code}"))
    db.commit()
    db.refresh(pb)
    record_audit(db, actor=admin.username, action="playbook.deactivated", target_type="playbook", target_id=pb.id, ip_address=request.client.host if request.client else "")
    return _serialize_playbook(pb)


@router.get("/incidents/{incident_id}/recommended-playbook")
def recommend_playbook_for_incident(
    incident_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(db, admin, inc.venue_id, allow_platform_default=True)

    pb = _recommend_playbook_for_incident(db, inc)
    executions = db.query(PlaybookExecution).filter(PlaybookExecution.incident_id == inc.id).order_by(PlaybookExecution.initiated_at.desc()).all()
    return {
        "incident_id": inc.id,
        "recommended": _serialize_playbook(pb) if pb else None,
        "executions": [_serialize_execution(db, e) for e in executions],
    }


@router.get("/incidents/{incident_id}/playbook-executions")
def list_incident_executions(
    incident_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(db, admin, inc.venue_id, allow_platform_default=True)
    executions = db.query(PlaybookExecution).filter(PlaybookExecution.incident_id == inc.id).order_by(PlaybookExecution.initiated_at.desc()).all()
    return {"items": [_serialize_execution(db, e) for e in executions]}


@router.post("/incidents/{incident_id}/playbook-executions", status_code=status.HTTP_201_CREATED)
def start_playbook_execution(
    incident_id: str,
    body: ExecutionStartBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder(admin)
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue_access(db, admin, inc.venue_id, allow_platform_default=True)

    active_dup = (
        db.query(PlaybookExecution)
        .filter(PlaybookExecution.incident_id == inc.id, PlaybookExecution.status.in_(["active", "escalated"]))
        .first()
    )
    if active_dup:
        raise HTTPException(status_code=409, detail="An active playbook execution already exists for this incident")

    if body.playbook_id:
        pb = db.query(ResponsePlaybook).filter(ResponsePlaybook.id == body.playbook_id).first()
        if not pb or not pb.is_active:
            raise HTTPException(status_code=404, detail="Active playbook not found")
        _enforce_venue_access(db, admin, pb.venue_id, allow_platform_default=True)
    else:
        pb = _recommend_playbook_for_incident(db, inc)
        if not pb:
            raise HTTPException(status_code=404, detail="No active playbook available")

    ver = (
        db.query(PlaybookVersion)
        .filter(PlaybookVersion.playbook_id == pb.id, PlaybookVersion.version_number == pb.active_version)
        .first()
    ) or (max(pb.versions, key=lambda v: v.version_number) if pb.versions else None)
    if not ver:
        raise HTTPException(status_code=422, detail="Playbook has no versioned steps")

    exe = PlaybookExecution(
        incident_id=inc.id,
        playbook_id=pb.id,
        version_id=ver.id,
        venue_id=inc.venue_id,
        status="active",
        initiated_by=admin.username,
        escalation_level=0,
        version=1,
    )
    db.add(exe)
    db.flush()

    for step in sorted(ver.steps, key=lambda s: s.step_order):
        db.add(
            PlaybookActionExecution(
                execution_id=exe.id,
                step_id=step.id,
                step_order=step.step_order,
                title=step.title,
                instruction=step.instruction,
                responsible_role=step.responsible_role,
                requires_approval=bool(step.requires_approval),
                status="pending",
                approval_status="pending" if step.requires_approval else "not_required",
            )
        )

    db.add(
        PlaybookAuditEvent(
            execution_id=exe.id,
            playbook_id=pb.id,
            venue_id=inc.venue_id,
            event_type="execution_initiated",
            actor_label=admin.username,
            actor_role=getattr(admin, "role", "admin"),
            detail=f"Initiated playbook {pb.code} v{ver.version_number} for incident {inc.code}",
        )
    )
    db.add(
        IncidentEvent(
            incident_id=inc.id,
            event_type="playbook_initiated",
            actor_label=admin.username,
            note=f"Initiated playbook {pb.code} ({pb.name})",
        )
    )
    db.commit()
    db.refresh(exe)
    record_audit(db, actor=admin.username, action="playbook.execution_started", target_type="playbook_execution", target_id=exe.id, ip_address=request.client.host if request.client else "")
    return _serialize_execution(db, exe)


@router.post("/playbook-executions/{execution_id}/actions/{action_id}")
def update_action_execution(
    execution_id: str,
    action_id: str,
    body: ActionUpdateBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder(admin)
    exe = db.query(PlaybookExecution).filter(PlaybookExecution.id == execution_id).first()
    if not exe:
        raise HTTPException(status_code=404, detail="Playbook execution not found")
    _enforce_venue_access(db, admin, exe.venue_id, allow_platform_default=True)
    _check_exec_version(exe, body.expected_version)

    act = (
        db.query(PlaybookActionExecution)
        .filter(PlaybookActionExecution.id == action_id, PlaybookActionExecution.execution_id == exe.id)
        .first()
    )
    if not act:
        raise HTTPException(status_code=404, detail="Action step not found")

    if body.status not in VALID_ACTION_TRANSITIONS.get(act.status, set()):
        raise HTTPException(status_code=422, detail=f"Invalid action transition from '{act.status}' to '{body.status}'")

    if body.status in ("blocked", "skipped") and not body.reason.strip():
        raise HTTPException(status_code=422, detail=f"A reason is required when marking an action as '{body.status}'")

    if body.status == "completed" and act.requires_approval and act.approval_status != "approved":
        raise HTTPException(status_code=422, detail="Supervisor approval is required before completing this step")

    now = datetime.now(timezone.utc)
    if not act.acknowledged_at:
        act.acknowledged_at = now
        act.acknowledged_by = admin.username
    if body.assigned_user is not None:
        act.assigned_user = body.assigned_user.strip()
    elif not act.assigned_user:
        act.assigned_user = admin.username

    if body.status == "in_progress" and not act.started_at:
        act.started_at = now
    if body.status in ("completed", "skipped"):
        act.completed_at = now

    prev_status = act.status
    act.status = body.status
    if body.reason.strip():
        act.reason = body.reason.strip()
    act.updated_at = now

    exe.version = int(exe.version or 1) + 1
    db.flush()

    all_actions = db.query(PlaybookActionExecution).filter(PlaybookActionExecution.execution_id == exe.id).all()
    if all_actions and all(a.status in ("completed", "skipped") for a in all_actions):
        exe.status = "completed"
        exe.completed_at = now

    db.add(
        PlaybookAuditEvent(
            execution_id=exe.id,
            playbook_id=exe.playbook_id,
            venue_id=exe.venue_id,
            event_type=f"action_{body.status}",
            actor_label=admin.username,
            actor_role=getattr(admin, "role", "admin"),
            detail=f"Step #{act.step_order} '{act.title}': {prev_status} -> {body.status}" + (f" ({body.reason.strip()})" if body.reason.strip() else ""),
        )
    )
    db.commit()
    db.refresh(exe)
    record_audit(db, actor=admin.username, action=f"playbook.action_{body.status}", target_type="playbook_execution", target_id=exe.id, ip_address=request.client.host if request.client else "")
    return _serialize_execution(db, exe)


@router.post("/playbook-executions/{execution_id}/actions/{action_id}/approve")
def approve_action_execution(
    execution_id: str,
    action_id: str,
    body: ActionApprovalBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    role = getattr(admin, "role", "admin")
    if role not in ("super_admin", "admin", "supervisor", "operator"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Supervisor or admin role required for approval")

    exe = db.query(PlaybookExecution).filter(PlaybookExecution.id == execution_id).first()
    if not exe:
        raise HTTPException(status_code=404, detail="Playbook execution not found")
    _enforce_venue_access(db, admin, exe.venue_id, allow_platform_default=True)
    _check_exec_version(exe, body.expected_version)

    act = (
        db.query(PlaybookActionExecution)
        .filter(PlaybookActionExecution.id == action_id, PlaybookActionExecution.execution_id == exe.id)
        .first()
    )
    if not act:
        raise HTTPException(status_code=404, detail="Action step not found")

    now = datetime.now(timezone.utc)
    act.approval_status = body.decision
    if not act.acknowledged_at:
        act.acknowledged_at = now
        act.acknowledged_by = admin.username
    act.updated_at = now
    exe.version = int(exe.version or 1) + 1

    db.add(
        PlaybookApproval(
            action_execution_id=act.id,
            execution_id=exe.id,
            decision=body.decision,
            decided_by=admin.username,
            comment=body.comment.strip(),
        )
    )
    db.add(
        PlaybookAuditEvent(
            execution_id=exe.id,
            playbook_id=exe.playbook_id,
            venue_id=exe.venue_id,
            event_type=f"approval_{body.decision}",
            actor_label=admin.username,
            actor_role=role,
            detail=f"Step #{act.step_order} '{act.title}' {body.decision}" + (f": {body.comment.strip()}" if body.comment.strip() else ""),
        )
    )
    db.commit()
    db.refresh(exe)
    record_audit(db, actor=admin.username, action=f"playbook.approval_{body.decision}", target_type="playbook_execution", target_id=exe.id, ip_address=request.client.host if request.client else "")
    return _serialize_execution(db, exe)


@router.post("/playbook-executions/{execution_id}/escalate")
def escalate_playbook_execution(
    execution_id: str,
    body: ExecutionEscalateBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder(admin)
    exe = db.query(PlaybookExecution).filter(PlaybookExecution.id == execution_id).first()
    if not exe:
        raise HTTPException(status_code=404, detail="Playbook execution not found")
    _enforce_venue_access(db, admin, exe.venue_id, allow_platform_default=True)
    _check_exec_version(exe, body.expected_version)

    now = datetime.now(timezone.utc)
    next_level = int(exe.escalation_level or 0) + 1
    dedup_key = f"esc:{exe.id}:L{next_level}:{body.notify_team}"

    exe.escalation_level = next_level
    exe.status = "escalated"
    exe.version = int(exe.version or 1) + 1

    inc = db.query(Incident).filter(Incident.id == exe.incident_id).first()
    notification_results = []
    if exe.last_notification_key != dedup_key:
        notification_results = _dispatch_escalation_notifications(
            db, exe, inc, f"Playbook escalation L{next_level}: {body.reason.strip()}", notify_team=body.notify_team
        )
        exe.last_notified_at = now
        exe.last_notification_key = dedup_key

    db.add(
        PlaybookAuditEvent(
            execution_id=exe.id,
            playbook_id=exe.playbook_id,
            venue_id=exe.venue_id,
            event_type="execution_escalated",
            actor_label=admin.username,
            actor_role=getattr(admin, "role", "admin"),
            detail=f"Escalated execution to Level {next_level}: {body.reason.strip()} (channels={len(notification_results)})",
        )
    )
    db.commit()
    db.refresh(exe)
    record_audit(db, actor=admin.username, action="playbook.escalated", target_type="playbook_execution", target_id=exe.id, ip_address=request.client.host if request.client else "")
    payload = _serialize_execution(db, exe)
    payload["notification_results"] = notification_results
    return payload


@router.post("/playbook-executions/check-escalations")
def check_time_based_escalations(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Evaluate active executions for overdue acknowledgements/reminders without duplicate notifications."""
    _forbid_responder(admin)
    now = datetime.now(timezone.utc)
    active_execs = db.query(PlaybookExecution).filter(PlaybookExecution.status == "active").all()
    checked = 0
    notifications_sent = 0
    escalated_ids: list[str] = []

    for exe in active_execs:
        checked += 1
        pb = db.query(ResponsePlaybook).filter(ResponsePlaybook.id == exe.playbook_id).first()
        inc = db.query(Incident).filter(Incident.id == exe.incident_id).first()
        if not pb:
            continue
        esc_after = timedelta(minutes=int(pb.escalation_minutes or 5))
        rem_after = timedelta(minutes=int(pb.reminder_minutes or 3))
        initiated = _aware(exe.initiated_at) or now
        unacked = all(a.acknowledged_at is None for a in exe.actions)

        if unacked and (now - initiated) >= esc_after:
            dedup_key = f"auto_esc:{exe.id}:L1"
            if exe.last_notification_key != dedup_key:
                exe.escalation_level = int(exe.escalation_level or 0) + 1
                exe.status = "escalated"
                exe.last_notification_key = dedup_key
                exe.last_notified_at = now
                exe.version = int(exe.version or 1) + 1
                _dispatch_escalation_notifications(db, exe, inc, f"Auto-escalation: {pb.name} unacknowledged after {pb.escalation_minutes}m")
                db.add(PlaybookAuditEvent(execution_id=exe.id, playbook_id=pb.id, venue_id=exe.venue_id, event_type="auto_escalated", actor_label="system", actor_role="system", detail=f"Auto-escalated after {pb.escalation_minutes}m without acknowledgement"))
                notifications_sent += 1
                escalated_ids.append(exe.id)
        elif unacked and (now - initiated) >= rem_after:
            dedup_key = f"reminder:{exe.id}:R1"
            if exe.last_notification_key != dedup_key:
                exe.last_notification_key = dedup_key
                exe.last_notified_at = now
                _dispatch_escalation_notifications(db, exe, inc, f"Acknowledgement reminder: {pb.name}")
                db.add(PlaybookAuditEvent(execution_id=exe.id, playbook_id=pb.id, venue_id=exe.venue_id, event_type="reminder_sent", actor_label="system", actor_role="system", detail=f"Sent acknowledgement reminder after {pb.reminder_minutes}m"))
                notifications_sent += 1

    db.commit()
    return {"checked": checked, "notifications_sent": notifications_sent, "escalated_ids": escalated_ids}
