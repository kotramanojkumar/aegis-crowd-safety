"""Phase 3.3: Responder Management, Intelligent Dispatch Engine, Notifications & Analytics."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .db import get_db
from .models import (
    AdminAccount,
    DispatchAssignment,
    DispatchAuditEvent,
    DispatchStatusEvent,
    Incident,
    IncidentEvent,
    PlaybookActionExecution,
    PlaybookExecution,
    Responder,
    ResponderAvailability,
    ResponderDispatch,
    ResponderNotification,
    ResponderSkill,
    ResponderTeam,
    ResponderZoneAssignment,
)
from .notifications import dispatch_to_responder
from .rbac import assert_venue_access, get_authorized_venue_ids
from .routes_auth import get_current_admin

router = APIRouter(tags=["responders"])

VALID_TEAMS = (
    "security",
    "medical",
    "crowd_management",
    "technical_operations",
    "emergency_supervisors",
    "venue_administrators",
    "fire",
    "police",
)

VALID_DISPATCH_TRANSITIONS: dict[str, set[str]] = {
    "draft": {"authorized", "dispatched", "cancelled"},
    "authorized": {"dispatched", "cancelled"},
    "dispatched": {"acknowledged", "accepted", "rejected", "reassigned", "cancelled"},
    "acknowledged": {"accepted", "rejected", "en_route", "reassigned", "cancelled"},
    "accepted": {"en_route", "on_scene", "assisting", "completed", "reassigned", "cancelled"},
    "en_route": {"on_scene", "assisting", "completed", "reassigned", "cancelled"},
    "on_scene": {"assisting", "completed", "reassigned", "cancelled"},
    "assisting": {"completed", "reassigned", "cancelled"},
    "rejected": {"reassigned", "cancelled"},
    "completed": set(),
    "cancelled": set(),
    "reassigned": set(),
}

DEFAULT_TEAMS = [
    {"code": "security", "name": "Security", "description": "Perimeter and access control", "default_skills": ["crowd_control", "de_escalation"]},
    {"code": "medical", "name": "Medical", "description": "First aid and medical triage", "default_skills": ["first_aid", "cpr"]},
    {"code": "crowd_management", "name": "Crowd Management", "description": "Egress flow and density marshals", "default_skills": ["egress_marshal", "crowd_control"]},
    {"code": "technical_operations", "name": "Technical Operations", "description": "Cameras, telemetry, and PA systems", "default_skills": ["cctv_triage", "radio_ops"]},
    {"code": "emergency_supervisors", "name": "Emergency Supervisors", "description": "Command oversight and escalation leads", "default_skills": ["incident_command", "de_escalation"]},
    {"code": "venue_administrators", "name": "Venue Administrators", "description": "Facility operations and coordination", "default_skills": ["incident_command"]},
]

DEFAULT_SKILLS = [
    {"code": "first_aid", "name": "First Aid Certified", "category": "medical", "description": "Basic medical first aid"},
    {"code": "cpr", "name": "CPR / AED", "category": "medical", "description": "Cardiopulmonary resuscitation"},
    {"code": "crowd_control", "name": "Crowd Control", "category": "crowd", "description": "High-density flow management"},
    {"code": "egress_marshal", "name": "Egress Marshal", "category": "crowd", "description": "Exit lane and evacuation marshaling"},
    {"code": "de_escalation", "name": "De-escalation", "category": "security", "description": "Verbal conflict de-escalation"},
    {"code": "cctv_triage", "name": "CCTV & Sensor Triage", "category": "technical", "description": "Camera and telemetry diagnostics"},
    {"code": "radio_ops", "name": "Radio Dispatch Ops", "category": "technical", "description": "Multi-channel comms"},
    {"code": "incident_command", "name": "Incident Command", "category": "command", "description": "Supervisor coordination"},
]


class ResponderCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    account_username: str = Field(default="", max_length=64)
    role: str = Field(default="responder", max_length=32)
    team: str = Field(pattern="^(security|medical|crowd_management|technical_operations|emergency_supervisors|venue_administrators|fire|police)$")
    phone: str = Field(default="", max_length=32)
    email: str = Field(default="", max_length=120)
    telegram_chat_id: str = Field(default="", max_length=64)
    skills: list[str] = Field(default_factory=list)
    venue_id: str | None = None
    assigned_zones: list[str] = Field(default_factory=list)
    availability_status: str = Field(default="available", pattern="^(available|assigned|busy|unavailable|off_duty)$")
    available: bool = True


class ResponderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    account_username: str | None = Field(default=None, max_length=64)
    role: str | None = Field(default=None, max_length=32)
    team: str | None = Field(default=None, pattern="^(security|medical|crowd_management|technical_operations|emergency_supervisors|venue_administrators|fire|police)$")
    phone: str | None = None
    email: str | None = None
    telegram_chat_id: str | None = None
    skills: list[str] | None = None
    assigned_zones: list[str] | None = None
    account_status: str | None = Field(default=None, pattern="^(active|inactive)$")
    available: bool | None = None


class AvailabilityUpdateBody(BaseModel):
    availability_status: str = Field(pattern="^(available|assigned|busy|unavailable|off_duty)$")
    is_override: bool = False
    reason: str = Field(default="", max_length=500)


class ZoneCheckInBody(BaseModel):
    zone_id: str = Field(min_length=1, max_length=64)
    source: str = Field(default="manual_checkin", pattern="^(manual_checkin|supervisor_assigned|explicit_opt_in)$")
    confidence: str = Field(default="high", pattern="^(high|medium|low)$")


class TeamCreateBody(BaseModel):
    code: str = Field(min_length=2, max_length=48)
    name: str = Field(min_length=2, max_length=100)
    description: str = Field(default="", max_length=500)
    default_skills: list[str] = Field(default_factory=list)


class SkillCreateBody(BaseModel):
    code: str = Field(min_length=2, max_length=48)
    name: str = Field(min_length=2, max_length=100)
    category: str = Field(default="crowd", max_length=32)
    description: str = Field(default="", max_length=500)


class RecommendationRequest(BaseModel):
    required_role: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    zone_id: str | None = None
    playbook_action_id: str | None = None
    include_unavailable_override: bool = False
    override_reason: str = Field(default="", max_length=500)
    availability_weight: float = Field(default=30.0, ge=0.0, le=100.0)
    skill_weight: float = Field(default=30.0, ge=0.0, le=100.0)
    role_weight: float = Field(default=15.0, ge=0.0, le=100.0)
    zone_weight: float = Field(default=15.0, ge=0.0, le=100.0)
    workload_weight: float = Field(default=10.0, ge=0.0, le=100.0)


class DispatchAssignmentCreate(BaseModel):
    incident_id: str
    responder_id: str
    playbook_execution_id: str | None = None
    playbook_action_id: str | None = None
    zone_id: str | None = None
    responsibility: str = Field(default="Incident Response", max_length=160)
    required_role: str = Field(default="responder", max_length=32)
    required_skills: list[str] = Field(default_factory=list)
    initial_status: str = Field(default="dispatched", pattern="^(draft|authorized|dispatched)$")
    supervisor_override: bool = False
    allow_duplicate: bool = False
    suitability_score: float | None = None
    recommendation_reasons: list[str] = Field(default_factory=list)


class DispatchTransitionBody(BaseModel):
    to_status: str = Field(pattern="^(authorized|dispatched|acknowledged|accepted|rejected|en_route|on_scene|assisting|completed|cancelled|reassigned)$")
    reason: str = Field(default="", max_length=1000)
    expected_version: int | None = None


class DispatchReassignBody(BaseModel):
    new_responder_id: str
    reason: str = Field(min_length=2, max_length=1000)
    expected_version: int | None = None


class DispatchRequest(BaseModel):
    responder_id: str | None = None
    team: str | None = Field(default=None, pattern="^(security|medical|crowd_management|technical_operations|emergency_supervisors|venue_administrators|fire|police)$")


class ResponderActionBody(BaseModel):
    action: str = Field(pattern="^(accept|decline|reached|note)$")
    eta_minutes: int | None = Field(default=None, ge=0, le=240)
    note: str = Field(default="", max_length=1000)
    lat: float | None = None
    lng: float | None = None


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _aware(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _enforce_venue(db: Session, admin: AdminAccount, venue_id: str | None) -> None:
    if venue_id:
        assert_venue_access(db, admin, venue_id)


def _forbid_responder_role(admin: AdminAccount) -> None:
    if getattr(admin, "role", "admin") == "responder":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions for dispatch management")


def ensure_default_teams_and_skills(db: Session) -> None:
    changed = False
    for t in DEFAULT_TEAMS:
        if not db.query(ResponderTeam).filter(ResponderTeam.code == t["code"]).first():
            db.add(ResponderTeam(**t))
            changed = True
    for s in DEFAULT_SKILLS:
        if not db.query(ResponderSkill).filter(ResponderSkill.code == s["code"]).first():
            db.add(ResponderSkill(**s))
            changed = True
    if changed:
        db.commit()


def _serialize_responder(r: Responder) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "account_username": getattr(r, "account_username", "") or "",
        "role": r.role or "responder",
        "team": r.team,
        "phone": r.phone,
        "email": r.email,
        "telegram_chat_id": r.telegram_chat_id,
        "skills": r.skills or [],
        "venue_id": r.venue_id,
        "assigned_zones": r.assigned_zones or [],
        "availability_status": r.availability_status or ("available" if r.available else "unavailable"),
        "active_assignment_count": int(r.active_assignment_count or 0),
        "account_status": r.account_status or "active",
        "available": bool(r.available),
        "current_zone_id": r.current_zone_id,
        "location_sharing_enabled": bool(r.location_sharing_enabled),
        "location_confidence": r.location_confidence or "manual",
        "location_updated_at": r.location_updated_at.isoformat() if r.location_updated_at else None,
        "created_at": r.created_at.isoformat() if r.created_at else None,
        "updated_at": r.updated_at.isoformat() if r.updated_at else None,
    }


def _serialize_assignment(db: Session, a: DispatchAssignment) -> dict:
    resp = db.query(Responder).filter(Responder.id == a.responder_id).first()
    inc = db.query(Incident).filter(Incident.id == a.incident_id).first()
    notifs = db.query(ResponderNotification).filter(ResponderNotification.assignment_id == a.id).all()
    return {
        "id": a.id,
        "incident_id": a.incident_id,
        "incident_code": inc.code if inc else "",
        "incident_title": inc.title if inc else "",
        "incident_severity": inc.severity if inc else "",
        "responder_id": a.responder_id,
        "responder_name": resp.name if resp else "",
        "responder_team": resp.team if resp else "",
        "playbook_execution_id": a.playbook_execution_id,
        "playbook_action_id": a.playbook_action_id,
        "venue_id": a.venue_id,
        "zone_id": a.zone_id,
        "responsibility": a.responsibility,
        "required_role": a.required_role,
        "required_skills": a.required_skills or [],
        "status": a.status,
        "suitability_score": a.suitability_score,
        "recommendation_reasons": a.recommendation_reasons or [],
        "rejection_reason": a.rejection_reason or "",
        "authorized_by": a.authorized_by or "",
        "created_by": a.created_by,
        "version": int(a.version or 1),
        "dispatched_at": a.dispatched_at.isoformat() if a.dispatched_at else None,
        "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
        "accepted_at": a.accepted_at.isoformat() if a.accepted_at else None,
        "arrived_at": a.arrived_at.isoformat() if a.arrived_at else None,
        "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "notifications": [
            {
                "id": n.id,
                "channel": n.channel,
                "delivery_status": n.delivery_status,
                "retry_count": n.retry_count,
                "last_error": n.last_error,
                "sent_at": n.sent_at.isoformat() if n.sent_at else None,
            }
            for n in notifs
        ],
        "events": [
            {
                "id": ev.id,
                "from_status": ev.from_status,
                "to_status": ev.to_status,
                "actor_label": ev.actor_label,
                "reason": ev.reason,
                "created_at": ev.created_at.isoformat() if ev.created_at else None,
            }
            for ev in sorted(a.status_events, key=lambda x: x.created_at)
        ],
    }


def _sync_responder_workload(db: Session, resp: Responder) -> None:
    active_cnt = (
        db.query(DispatchAssignment)
        .filter(
            DispatchAssignment.responder_id == resp.id,
            DispatchAssignment.status.in_(["dispatched", "acknowledged", "accepted", "en_route", "on_scene", "assisting"]),
        )
        .count()
    )
    resp.active_assignment_count = active_cnt
    if active_cnt > 0 and resp.availability_status == "available":
        resp.availability_status = "assigned"
    elif active_cnt == 0 and resp.availability_status == "assigned":
        resp.availability_status = "available"
    resp.available = resp.availability_status == "available" and resp.account_status == "active"


@router.get("/api/v1/responders/teams")
def list_teams(admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    ensure_default_teams_and_skills(db)
    rows = db.query(ResponderTeam).order_by(ResponderTeam.name.asc()).all()
    return {"items": [{"id": t.id, "code": t.code, "name": t.name, "description": t.description, "default_skills": t.default_skills or []} for t in rows]}


@router.post("/api/v1/responders/teams", status_code=status.HTTP_201_CREATED)
def create_team(body: TeamCreateBody, admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    _forbid_responder_role(admin)
    code = body.code.strip().lower()
    if db.query(ResponderTeam).filter(ResponderTeam.code == code).first():
        raise HTTPException(status_code=409, detail="Team code already exists")
    t = ResponderTeam(code=code, name=body.name.strip(), description=body.description.strip(), default_skills=body.default_skills)
    db.add(t)
    db.commit()
    db.refresh(t)
    return {"id": t.id, "code": t.code, "name": t.name, "description": t.description, "default_skills": t.default_skills or []}


@router.get("/api/v1/responders/skills")
def list_skills(admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    ensure_default_teams_and_skills(db)
    rows = db.query(ResponderSkill).order_by(ResponderSkill.name.asc()).all()
    return {"items": [{"id": s.id, "code": s.code, "name": s.name, "category": s.category, "description": s.description} for s in rows]}


@router.post("/api/v1/responders/skills", status_code=status.HTTP_201_CREATED)
def create_skill(body: SkillCreateBody, admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    _forbid_responder_role(admin)
    code = body.code.strip().lower()
    if db.query(ResponderSkill).filter(ResponderSkill.code == code).first():
        raise HTTPException(status_code=409, detail="Skill code already exists")
    s = ResponderSkill(code=code, name=body.name.strip(), category=body.category.strip(), description=body.description.strip())
    db.add(s)
    db.commit()
    db.refresh(s)
    return {"id": s.id, "code": s.code, "name": s.name, "category": s.category, "description": s.description}


@router.get("/api/v1/responders")
def list_responders(
    team: str | None = None,
    skill: str | None = None,
    availability_status: str | None = None,
    venue_id: str | None = None,
    account_status: str | None = None,
    q: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    ensure_default_teams_and_skills(db)
    query = db.query(Responder)
    if venue_id:
        assert_venue_access(db, admin, venue_id)
        query = query.filter(Responder.venue_id == venue_id)
    else:
        allowed_venues = get_authorized_venue_ids(db, admin)
        if allowed_venues is not None:
            query = query.filter(Responder.venue_id.in_(allowed_venues)) if allowed_venues else query.filter(False)

    if team:
        query = query.filter(Responder.team == team)
    if availability_status:
        query = query.filter(Responder.availability_status == availability_status)
    if account_status:
        query = query.filter(Responder.account_status == account_status)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter((Responder.name.ilike(like)) | (Responder.role.ilike(like)))

    rows = query.order_by(Responder.name.asc()).all()
    if skill:
        rows = [r for r in rows if skill in (r.skills or [])]
    return {"items": [_serialize_responder(r) for r in rows]}


@router.post("/api/v1/responders", status_code=status.HTTP_201_CREATED)
def create_responder(
    body: ResponderCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder_role(admin)
    target_venue = body.venue_id or getattr(admin, "venue_id", None)
    if target_venue:
        assert_venue_access(db, admin, target_venue)
    avail_status = body.availability_status if body.available else "unavailable"
    r = Responder(
        name=body.name.strip(),
        account_username=body.account_username.strip(),
        role=body.role.strip(),
        team=body.team,
        phone=body.phone.strip(),
        email=body.email.strip(),
        telegram_chat_id=body.telegram_chat_id.strip(),
        skills=body.skills,
        venue_id=target_venue,
        assigned_zones=body.assigned_zones,
        availability_status=avail_status,
        available=(avail_status == "available"),
        account_status="active",
        location_sharing_enabled=False,
    )
    db.add(r)
    db.flush()
    db.add(
        DispatchAuditEvent(
            venue_id=target_venue,
            responder_id=r.id,
            event_type="responder.created",
            actor_label=admin.username,
            detail=f"Created responder {r.name} ({r.team}, role={r.role})",
        )
    )
    db.commit()
    db.refresh(r)
    record_audit(db, actor=admin.username, action="responder.created", target_type="responder", target_id=r.id, ip_address=request.client.host if request.client else "")
    return _serialize_responder(r)


@router.patch("/api/v1/responders/{responder_id}")
def update_responder(
    responder_id: str,
    body: ResponderUpdate,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder_role(admin)
    r = db.query(Responder).filter(Responder.id == responder_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Responder not found")
    _enforce_venue(db, admin, r.venue_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(r, k, v)
    if body.account_status == "inactive":
        r.availability_status = "off_duty"
        r.available = False
    r.updated_at = datetime.now(timezone.utc)
    db.add(DispatchAuditEvent(venue_id=r.venue_id, responder_id=r.id, event_type="responder.updated", actor_label=admin.username, detail=f"Updated responder {r.name}"))
    db.commit()
    db.refresh(r)
    return _serialize_responder(r)


@router.post("/api/v1/responders/{responder_id}/availability")
def update_responder_availability(
    responder_id: str,
    body: AvailabilityUpdateBody,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder_role(admin)
    r = db.query(Responder).filter(Responder.id == responder_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Responder not found")
    _enforce_venue(db, admin, r.venue_id)
    prev = r.availability_status or "available"
    r.availability_status = body.availability_status
    r.available = body.availability_status == "available" and r.account_status == "active"
    r.updated_at = datetime.now(timezone.utc)

    db.add(
        ResponderAvailability(
            responder_id=r.id,
            previous_status=prev,
            new_status=body.availability_status,
            is_override=body.is_override,
            reason=body.reason.strip(),
            changed_by=admin.username,
        )
    )
    db.add(
        DispatchAuditEvent(
            venue_id=r.venue_id,
            responder_id=r.id,
            event_type="responder.availability_changed",
            actor_label=admin.username,
            detail=f"{prev} -> {body.availability_status}" + (f" (override: {body.reason.strip()})" if body.is_override else ""),
        )
    )
    db.commit()
    db.refresh(r)
    return _serialize_responder(r)


@router.post("/api/v1/responders/{responder_id}/zone")
def assign_or_checkin_zone(
    responder_id: str,
    body: ZoneCheckInBody,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    r = db.query(Responder).filter(Responder.id == responder_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Responder not found")
    _enforce_venue(db, admin, r.venue_id)

    now = datetime.now(timezone.utc)
    r.current_zone_id = body.zone_id.strip()
    zones = list(r.assigned_zones or [])
    if r.current_zone_id not in zones:
        zones.append(r.current_zone_id)
        r.assigned_zones = zones
    r.location_confidence = body.confidence
    r.location_updated_at = now

    db.add(
        ResponderZoneAssignment(
            responder_id=r.id,
            venue_id=r.venue_id,
            zone_id=r.current_zone_id,
            source=body.source,
            confidence=body.confidence,
            is_active=True,
            assigned_by=admin.username,
        )
    )
    db.add(
        DispatchAuditEvent(
            venue_id=r.venue_id,
            responder_id=r.id,
            event_type="responder.zone_updated",
            actor_label=admin.username,
            detail=f"Zone={r.current_zone_id} ({body.source}, confidence={body.confidence})",
        )
    )
    db.commit()
    db.refresh(r)
    return _serialize_responder(r)


@router.delete("/api/v1/responders/{responder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_responder(
    responder_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> None:
    _forbid_responder_role(admin)
    r = db.query(Responder).filter(Responder.id == responder_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Responder not found")
    _enforce_venue(db, admin, r.venue_id)
    db.delete(r)
    db.commit()


@router.post("/api/v1/incidents/{incident_id}/responder-recommendations")
def recommend_responders(
    incident_id: str,
    body: RecommendationRequest,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue(db, admin, inc.venue_id)

    target_zone = body.zone_id or inc.zone_id
    req_role = body.required_role
    req_skills = set(body.required_skills)

    if body.playbook_action_id:
        act = db.query(PlaybookActionExecution).filter(PlaybookActionExecution.id == body.playbook_action_id).first()
        if act and not req_role:
            req_role = act.responsible_role

    q = db.query(Responder).filter(Responder.account_status == "active")
    if inc.venue_id:
        q = q.filter((Responder.venue_id == inc.venue_id) | (Responder.venue_id.is_(None)))
    else:
        allowed_venues = get_authorized_venue_ids(db, admin)
        if allowed_venues is not None:
            if allowed_venues:
                q = q.filter((Responder.venue_id.in_(allowed_venues)) | (Responder.venue_id.is_(None)))
            else:
                q = q.filter(Responder.venue_id.is_(None))
    candidates = q.all()

    total_weight = max(1.0, body.availability_weight + body.skill_weight + body.role_weight + body.zone_weight + body.workload_weight)
    recommendations = []

    for r in candidates:
        avail = r.availability_status or ("available" if r.available else "unavailable")
        if avail in ("unavailable", "off_duty") and not body.include_unavailable_override:
            continue

        reasons: list[str] = []
        avail_pts = 1.0 if avail == "available" else (0.5 if avail == "assigned" else (0.2 if avail == "busy" else 0.0))
        if avail == "available":
            reasons.append("Currently available")
        elif avail in ("unavailable", "off_duty"):
            reasons.append(f"Included via supervisor override (status: {avail})")
        else:
            reasons.append(f"Status: {avail}")

        resp_skills = set(r.skills or [])
        if req_skills:
            matched = req_skills & resp_skills
            skill_pts = len(matched) / len(req_skills)
            if matched:
                reasons.append(f"Matched skills: {', '.join(sorted(matched))}")
            else:
                reasons.append("No required skills matched")
        else:
            skill_pts = 1.0 if resp_skills else 0.6

        role_pts = 1.0 if (not req_role or r.role == req_role or r.team == req_role) else 0.3
        if req_role and (r.role == req_role or r.team == req_role):
            reasons.append(f"Compatible role/team ({r.team})")

        zone_pts = 0.0
        if target_zone and (r.current_zone_id == target_zone or target_zone in (r.assigned_zones or [])):
            zone_pts = 1.0
            reasons.append(f"Operational zone match: {target_zone} (zone assignment, not GPS distance)")
        elif not target_zone:
            zone_pts = 0.5

        workload = int(r.active_assignment_count or 0)
        workload_pts = max(0.0, 1.0 - (workload * 0.25))
        if workload == 0:
            reasons.append("Zero active assignments")
        else:
            reasons.append(f"Current workload: {workload} active assignment(s)")

        raw = (
            avail_pts * body.availability_weight
            + skill_pts * body.skill_weight
            + role_pts * body.role_weight
            + zone_pts * body.zone_weight
            + workload_pts * body.workload_weight
        )
        score = round((raw / total_weight) * 100.0, 1)

        recommendations.append(
            {
                "responder": _serialize_responder(r),
                "suitability_score": score,
                "reasons": reasons,
                "requires_supervisor_authorization": True,
            }
        )

    recommendations.sort(key=lambda x: x["suitability_score"], reverse=True)
    return {
        "incident_id": inc.id,
        "requires_supervisor_authorization": True,
        "recommendations": recommendations,
    }


@router.get("/api/v1/dispatches")
def list_dispatches(
    incident_id: str | None = None,
    responder_id: str | None = None,
    status_filter: str | None = None,
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    query = db.query(DispatchAssignment)
    if venue_id:
        assert_venue_access(db, admin, venue_id)
        query = query.filter(DispatchAssignment.venue_id == venue_id)
    else:
        allowed_venues = get_authorized_venue_ids(db, admin)
        if allowed_venues is not None:
            query = query.filter(DispatchAssignment.venue_id.in_(allowed_venues)) if allowed_venues else query.filter(False)
    if incident_id:
        query = query.filter(DispatchAssignment.incident_id == incident_id)
    if responder_id:
        query = query.filter(DispatchAssignment.responder_id == responder_id)
    if status_filter:
        query = query.filter(DispatchAssignment.status == status_filter)
    rows = query.order_by(DispatchAssignment.created_at.desc()).limit(200).all()
    return {"items": [_serialize_assignment(db, a) for a in rows]}


@router.get("/api/v1/dispatches/analytics")
def dispatch_analytics(
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    r_q = db.query(Responder)
    a_q = db.query(DispatchAssignment)
    if venue_id:
        assert_venue_access(db, admin, venue_id)
        r_q = r_q.filter(Responder.venue_id == venue_id)
        a_q = a_q.filter(DispatchAssignment.venue_id == venue_id)
    else:
        allowed_venues = get_authorized_venue_ids(db, admin)
        if allowed_venues is not None:
            if allowed_venues:
                r_q = r_q.filter(Responder.venue_id.in_(allowed_venues))
                a_q = a_q.filter(DispatchAssignment.venue_id.in_(allowed_venues))
            else:
                r_q = r_q.filter(False)
                a_q = a_q.filter(False)

    responders = r_q.all()
    assignments = a_q.all()

    team_avail: dict[str, dict] = {}
    for r in responders:
        st = r.availability_status or ("available" if r.available else "unavailable")
        team_avail.setdefault(r.team, {"total": 0, "available": 0, "busy": 0, "off_duty": 0})
        team_avail[r.team]["total"] += 1
        if st == "available":
            team_avail[r.team]["available"] += 1
        elif st in ("assigned", "busy"):
            team_avail[r.team]["busy"] += 1
        else:
            team_avail[r.team]["off_duty"] += 1

    to_dispatch_sec: list[float] = []
    to_ack_sec: list[float] = []
    to_accept_sec: list[float] = []
    to_arrival_sec: list[float] = []

    for a in assignments:
        inc = db.query(Incident).filter(Incident.id == a.incident_id).first()
        if inc and inc.created_at and a.dispatched_at:
            to_dispatch_sec.append(max(0.0, (_aware(a.dispatched_at) - _aware(inc.created_at)).total_seconds()))
        if a.dispatched_at and a.acknowledged_at:
            to_ack_sec.append(max(0.0, (_aware(a.acknowledged_at) - _aware(a.dispatched_at)).total_seconds()))
        if a.dispatched_at and a.accepted_at:
            to_accept_sec.append(max(0.0, (_aware(a.accepted_at) - _aware(a.dispatched_at)).total_seconds()))
        if a.dispatched_at and a.arrived_at:
            to_arrival_sec.append(max(0.0, (_aware(a.arrived_at) - _aware(a.dispatched_at)).total_seconds()))

    total_a = len(assignments)
    completed_a = sum(1 for a in assignments if a.status == "completed")
    rejected_a = sum(1 for a in assignments if a.status == "rejected")
    reassigned_a = sum(1 for a in assignments if a.status == "reassigned")
    active_a = sum(1 for a in assignments if a.status in ("dispatched", "acknowledged", "accepted", "en_route", "on_scene", "assisting"))
    pending_ack_a = sum(1 for a in assignments if a.status == "dispatched")

    return {
        "total_responders": len(responders),
        "available_responders": sum(1 for r in responders if (r.availability_status or "available") == "available"),
        "busy_responders": sum(1 for r in responders if r.availability_status in ("assigned", "busy")),
        "off_duty_responders": sum(1 for r in responders if r.availability_status in ("unavailable", "off_duty")),
        "active_dispatches": active_a,
        "pending_acknowledgements": pending_ack_a,
        "total_assignments": total_a,
        "completion_rate_pct": round((completed_a / total_a) * 100, 1) if total_a else 0.0,
        "rejection_rate_pct": round((rejected_a / total_a) * 100, 1) if total_a else 0.0,
        "reassignment_rate_pct": round((reassigned_a / total_a) * 100, 1) if total_a else 0.0,
        "avg_time_to_dispatch_sec": round(sum(to_dispatch_sec) / len(to_dispatch_sec), 1) if to_dispatch_sec else None,
        "avg_time_to_ack_sec": round(sum(to_ack_sec) / len(to_ack_sec), 1) if to_ack_sec else None,
        "avg_time_to_accept_sec": round(sum(to_accept_sec) / len(to_accept_sec), 1) if to_accept_sec else None,
        "avg_time_to_arrival_sec": round(sum(to_arrival_sec) / len(to_arrival_sec), 1) if to_arrival_sec else None,
        "team_availability": team_avail,
    }


def _extract_delivery_statuses(delivery) -> list[str]:
    if isinstance(delivery, list):
        return [v.get("status", "") for v in delivery if isinstance(v, dict)]
    if isinstance(delivery, dict):
        return [v.get("status", "") for v in delivery.values() if isinstance(v, dict)]
    return []


def _send_assignment_notification(db: Session, a: DispatchAssignment, inc: Incident, resp: Responder) -> ResponderNotification:
    dedup_key = f"assign:{a.id}:v1"
    existing = db.query(ResponderNotification).filter(ResponderNotification.dedup_key == dedup_key).first()
    if existing:
        return existing

    payload = {
        "incident_code": inc.code,
        "severity": inc.severity,
        "responsibility": a.responsibility,
        "zone_id": a.zone_id or inc.zone_id,
    }
    delivery = dispatch_to_responder(
        name=resp.name,
        email=resp.email,
        phone=resp.phone,
        telegram_chat_id=resp.telegram_chat_id,
        subject=f"[{inc.severity.upper()}] Dispatch {inc.code}: {a.responsibility}",
        message=f"Incident {inc.code} ({inc.severity}): {a.responsibility} in zone {a.zone_id or inc.zone_id or 'unspecified'}",
    )
    # Determine truthful delivery status from provider result
    statuses = _extract_delivery_statuses(delivery)
    if "sent" in statuses:
        d_status = "sent"
    elif "failed" in statuses:
        d_status = "failed"
    else:
        d_status = "dry_run"

    notif = ResponderNotification(
        assignment_id=a.id,
        responder_id=resp.id,
        incident_id=inc.id,
        channel="multi" if statuses else "in_app",
        dedup_key=dedup_key,
        delivery_status=d_status,
        retry_count=0,
        payload=payload,
        sent_at=datetime.now(timezone.utc) if d_status == "sent" else None,
    )
    db.add(notif)
    return notif


@router.post("/api/v1/dispatches", status_code=status.HTTP_201_CREATED)
def create_dispatch_assignment(
    body: DispatchAssignmentCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder_role(admin)
    inc = db.query(Incident).filter(Incident.id == body.incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    resp = db.query(Responder).filter(Responder.id == body.responder_id).first()
    if not resp:
        raise HTTPException(status_code=404, detail="Responder not found")

    _enforce_venue(db, admin, inc.venue_id)
    _enforce_venue(db, admin, resp.venue_id)
    if inc.venue_id and resp.venue_id and inc.venue_id != resp.venue_id:
        raise HTTPException(status_code=403, detail="Cannot dispatch responder from another venue")

    if resp.account_status == "inactive":
        raise HTTPException(status_code=422, detail="Cannot dispatch an inactive responder")

    if resp.availability_status in ("unavailable", "off_duty") and not body.supervisor_override:
        raise HTTPException(status_code=422, detail=f"Responder is {resp.availability_status}; supervisor override required")

    if not body.allow_duplicate:
        dup = (
            db.query(DispatchAssignment)
            .filter(
                DispatchAssignment.incident_id == inc.id,
                DispatchAssignment.responder_id == resp.id,
                DispatchAssignment.responsibility == body.responsibility,
                DispatchAssignment.status.in_(["draft", "authorized", "dispatched", "acknowledged", "accepted", "en_route", "on_scene", "assisting"]),
            )
            .first()
        )
        if dup:
            raise HTTPException(status_code=409, detail="Active assignment already exists for this responder and responsibility")

    now = datetime.now(timezone.utc)
    a = DispatchAssignment(
        incident_id=inc.id,
        responder_id=resp.id,
        playbook_execution_id=body.playbook_execution_id,
        playbook_action_id=body.playbook_action_id,
        venue_id=inc.venue_id or resp.venue_id,
        zone_id=body.zone_id or inc.zone_id,
        responsibility=body.responsibility.strip(),
        required_role=body.required_role,
        required_skills=body.required_skills,
        status=body.initial_status,
        suitability_score=body.suitability_score,
        recommendation_reasons=body.recommendation_reasons,
        authorized_by=admin.username if body.initial_status in ("authorized", "dispatched") else "",
        created_by=admin.username,
        dispatched_at=now if body.initial_status == "dispatched" else None,
        version=1,
    )
    db.add(a)
    db.flush()

    db.add(
        DispatchStatusEvent(
            assignment_id=a.id,
            from_status="",
            to_status=body.initial_status,
            actor_label=admin.username,
            reason="Supervisor override" if body.supervisor_override else "Assignment created",
        )
    )
    if body.initial_status == "dispatched":
        _send_assignment_notification(db, a, inc, resp)
        _sync_responder_workload(db, resp)
        db.add(
            IncidentEvent(
                incident_id=inc.id,
                event_type="dispatched",
                actor_label=admin.username,
                note=f"Dispatched {resp.name} ({resp.team}) for '{a.responsibility}'",
            )
        )

    db.add(
        DispatchAuditEvent(
            venue_id=a.venue_id,
            incident_id=inc.id,
            assignment_id=a.id,
            responder_id=resp.id,
            event_type=f"dispatch.{body.initial_status}",
            actor_label=admin.username,
            detail=f"Assigned {resp.name} to {inc.code} ({a.responsibility})",
        )
    )
    db.commit()
    db.refresh(a)
    record_audit(db, actor=admin.username, action="dispatch.created", target_type="dispatch_assignment", target_id=a.id, ip_address=request.client.host if request.client else "")
    return _serialize_assignment(db, a)


@router.post("/api/v1/dispatches/{assignment_id}/transition")
def transition_dispatch_assignment(
    assignment_id: str,
    body: DispatchTransitionBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    a = db.query(DispatchAssignment).filter(DispatchAssignment.id == assignment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Dispatch assignment not found")
    _enforce_venue(db, admin, a.venue_id)
    if body.expected_version is not None and a.version != body.expected_version:
        raise HTTPException(status_code=409, detail=f"Concurrent assignment conflict (expected v{body.expected_version}, current v{a.version})")

    if body.to_status not in VALID_DISPATCH_TRANSITIONS.get(a.status, set()):
        raise HTTPException(status_code=422, detail=f"Invalid dispatch transition '{a.status}' -> '{body.to_status}'")
    if body.to_status == "rejected" and not body.reason.strip():
        raise HTTPException(status_code=422, detail="Rejection reason is required")

    now = datetime.now(timezone.utc)
    prev = a.status
    a.status = body.to_status
    a.version = int(a.version or 1) + 1
    a.updated_at = now
    if body.to_status == "authorized":
        a.authorized_by = admin.username
    elif body.to_status == "dispatched":
        a.authorized_by = a.authorized_by or admin.username
        a.dispatched_at = now
    elif body.to_status == "acknowledged":
        a.acknowledged_at = now
    elif body.to_status == "accepted":
        if not a.acknowledged_at:
            a.acknowledged_at = now
        a.accepted_at = now
    elif body.to_status == "rejected":
        a.rejection_reason = body.reason.strip()
    elif body.to_status == "on_scene":
        a.arrived_at = now
    elif body.to_status == "completed":
        a.completed_at = now

    resp = db.query(Responder).filter(Responder.id == a.responder_id).first()
    inc = db.query(Incident).filter(Incident.id == a.incident_id).first()
    if body.to_status == "dispatched" and resp and inc:
        _send_assignment_notification(db, a, inc, resp)
    if resp:
        _sync_responder_workload(db, resp)

    db.add(DispatchStatusEvent(assignment_id=a.id, from_status=prev, to_status=body.to_status, actor_label=admin.username, reason=body.reason.strip()))
    db.add(DispatchAuditEvent(venue_id=a.venue_id, incident_id=a.incident_id, assignment_id=a.id, responder_id=a.responder_id, event_type=f"dispatch.{body.to_status}", actor_label=admin.username, detail=f"{prev} -> {body.to_status}: {body.reason.strip()}"))
    db.commit()
    db.refresh(a)
    return _serialize_assignment(db, a)


@router.post("/api/v1/dispatches/{assignment_id}/reassign")
def reassign_dispatch(
    assignment_id: str,
    body: DispatchReassignBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder_role(admin)
    old = db.query(DispatchAssignment).filter(DispatchAssignment.id == assignment_id).first()
    if not old:
        raise HTTPException(status_code=404, detail="Dispatch assignment not found")
    _enforce_venue(db, admin, old.venue_id)
    if body.expected_version is not None and old.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Concurrent assignment conflict")
    if old.status in ("completed", "cancelled", "reassigned"):
        raise HTTPException(status_code=422, detail=f"Cannot reassign assignment in '{old.status}' state")

    new_resp = db.query(Responder).filter(Responder.id == body.new_responder_id).first()
    if not new_resp:
        raise HTTPException(status_code=404, detail="Replacement responder not found")
    _enforce_venue(db, admin, new_resp.venue_id)

    now = datetime.now(timezone.utc)
    prev = old.status
    old.status = "reassigned"
    old.version = int(old.version or 1) + 1
    old.updated_at = now
    db.add(DispatchStatusEvent(assignment_id=old.id, from_status=prev, to_status="reassigned", actor_label=admin.username, reason=body.reason.strip()))

    old_resp = db.query(Responder).filter(Responder.id == old.responder_id).first()
    if old_resp:
        _sync_responder_workload(db, old_resp)

    new_assign = DispatchAssignment(
        incident_id=old.incident_id,
        responder_id=new_resp.id,
        playbook_execution_id=old.playbook_execution_id,
        playbook_action_id=old.playbook_action_id,
        venue_id=old.venue_id,
        zone_id=old.zone_id,
        responsibility=old.responsibility,
        required_role=old.required_role,
        required_skills=old.required_skills,
        status="dispatched",
        authorized_by=admin.username,
        created_by=admin.username,
        dispatched_at=now,
        version=1,
    )
    db.add(new_assign)
    db.flush()
    db.add(DispatchStatusEvent(assignment_id=new_assign.id, from_status="", to_status="dispatched", actor_label=admin.username, reason=f"Reassigned from {old_resp.name if old_resp else old.responder_id}: {body.reason.strip()}"))
    inc = db.query(Incident).filter(Incident.id == old.incident_id).first()
    if inc:
        _send_assignment_notification(db, new_assign, inc, new_resp)
    _sync_responder_workload(db, new_resp)
    db.add(DispatchAuditEvent(venue_id=old.venue_id, incident_id=old.incident_id, assignment_id=new_assign.id, responder_id=new_resp.id, event_type="dispatch.reassigned", actor_label=admin.username, detail=f"Reassigned to {new_resp.name}: {body.reason.strip()}"))
    db.commit()
    db.refresh(new_assign)
    return _serialize_assignment(db, new_assign)


@router.post("/api/v1/dispatches/{assignment_id}/notifications/retry")
def retry_dispatch_notification(
    assignment_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    _forbid_responder_role(admin)
    a = db.query(DispatchAssignment).filter(DispatchAssignment.id == assignment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Dispatch assignment not found")
    _enforce_venue(db, admin, a.venue_id)
    notif = db.query(ResponderNotification).filter(ResponderNotification.assignment_id == a.id).first()
    if not notif:
        raise HTTPException(status_code=404, detail="Notification record not found")
    if notif.delivery_status in ("sent", "acknowledged"):
        return {"status": notif.delivery_status, "retried": False, "retry_count": notif.retry_count}

    resp = db.query(Responder).filter(Responder.id == a.responder_id).first()
    inc = db.query(Incident).filter(Incident.id == a.incident_id).first()
    if resp and inc:
        delivery = dispatch_to_responder(
            name=resp.name,
            email=resp.email,
            phone=resp.phone,
            telegram_chat_id=resp.telegram_chat_id,
            subject=f"[{inc.severity.upper()}] Dispatch Retry {inc.code}",
            message=f"Retry dispatch for {inc.code}: {a.responsibility}",
        )
        statuses = _extract_delivery_statuses(delivery)
        notif.retry_count = int(notif.retry_count or 0) + 1
        notif.delivery_status = "sent" if "sent" in statuses else ("failed" if "failed" in statuses else "dry_run")
        if notif.delivery_status == "sent":
            notif.sent_at = datetime.now(timezone.utc)
        db.commit()
    return {"status": notif.delivery_status, "retried": True, "retry_count": notif.retry_count}


# Preserved legacy/token-link dispatch endpoints
@router.post("/api/v1/incidents/{incident_id}/dispatch", status_code=status.HTTP_201_CREATED)
def dispatch_incident(
    incident_id: str,
    body: DispatchRequest,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    inc = db.query(Incident).filter(Incident.id == incident_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    _enforce_venue(db, admin, inc.venue_id)

    if body.responder_id:
        targets = db.query(Responder).filter(Responder.id == body.responder_id).all()
    elif body.team:
        targets = db.query(Responder).filter(Responder.team == body.team, Responder.available.is_(True)).all()
    else:
        raise HTTPException(status_code=400, detail="Specify responder_id or team")

    if not targets:
        raise HTTPException(status_code=404, detail="No matching available responders found")

    origin = str(request.base_url).rstrip("/")
    dispatches = []
    for resp in targets:
        raw_token = f"resp_{secrets.token_urlsafe(24)}"
        disp = ResponderDispatch(
            incident_id=inc.id,
            responder_id=resp.id,
            token_hash=_hash_token(raw_token),
            status="pending",
            expires_at=datetime.now(timezone.utc) + timedelta(hours=2),
        )
        db.add(disp)
        db.flush()
        respond_url = f"{origin}/respond/{raw_token}"
        delivery = dispatch_to_responder(
            name=resp.name,
            email=resp.email,
            phone=resp.phone,
            telegram_chat_id=resp.telegram_chat_id,
            subject=f"[{inc.severity.upper()}] CrowdSafety Dispatch: {inc.code}",
            message=f"Incident {inc.code}: {inc.title}\nRespond here (expires in 2h): {respond_url}",
        )
        db.add(
            IncidentEvent(
                incident_id=inc.id,
                event_type="dispatched",
                actor_label=admin.username,
                note=f"Dispatched {resp.name} ({resp.team})",
            )
        )
        dispatches.append(
            {
                "dispatch_id": disp.id,
                "responder_id": resp.id,
                "responder_name": resp.name,
                "respond_url": respond_url,
                "token": raw_token,
                "delivery": delivery,
            }
        )

    if inc.status in ("created", "acknowledged"):
        if not inc.acknowledged_at:
            inc.acknowledged_at = datetime.now(timezone.utc)
        inc.status = "assigned"
    db.commit()
    record_audit(db, actor=admin.username, action="incident.dispatched", target_type="incident", target_id=inc.id, ip_address=request.client.host if request.client else "")
    return {"incident_id": inc.id, "dispatches": dispatches}


def _get_valid_dispatch(token: str, db: Session) -> tuple[ResponderDispatch, Incident, Responder]:
    disp = db.query(ResponderDispatch).filter(ResponderDispatch.token_hash == _hash_token(token)).first()
    if not disp:
        raise HTTPException(status_code=404, detail="Invalid response link")
    exp = disp.expires_at if disp.expires_at.tzinfo else disp.expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        raise HTTPException(status_code=401, detail="Response link expired")
    inc = db.query(Incident).filter(Incident.id == disp.incident_id).first()
    resp = db.query(Responder).filter(Responder.id == disp.responder_id).first()
    if not inc or not resp:
        raise HTTPException(status_code=404, detail="Incident or responder not found")
    return disp, inc, resp


@router.get("/api/v1/respond/{token}")
def get_responder_view(token: str, db: Session = Depends(get_db)) -> dict:
    disp, inc, resp = _get_valid_dispatch(token, db)
    return {
        "dispatch_status": disp.status,
        "eta_minutes": disp.eta_minutes,
        "responder": {"name": resp.name, "team": resp.team},
        "incident": {
            "code": inc.code,
            "title": inc.title,
            "severity": inc.severity,
            "status": inc.status,
            "summary": inc.summary,
            "created_at": inc.created_at.isoformat() if inc.created_at else None,
        },
    }


@router.post("/api/v1/respond/{token}")
def submit_responder_action(token: str, body: ResponderActionBody, db: Session = Depends(get_db)) -> dict:
    disp, inc, resp = _get_valid_dispatch(token, db)
    now = datetime.now(timezone.utc)
    disp.responded_at = now
    if body.eta_minutes is not None:
        disp.eta_minutes = body.eta_minutes
    if body.lat is not None:
        disp.lat = body.lat
    if body.lng is not None:
        disp.lng = body.lng

    if body.action == "accept":
        disp.status = "accepted"
    elif body.action == "decline":
        disp.status = "declined"
    elif body.action == "reached":
        disp.status = "reached"
        if inc.status in ("created", "acknowledged", "assigned"):
            inc.status = "in_progress"

    # Synchronize matching active DispatchAssignment if present
    active_assignment = (
        db.query(DispatchAssignment)
        .filter(
            DispatchAssignment.incident_id == inc.id,
            DispatchAssignment.responder_id == resp.id,
            DispatchAssignment.status.notin_(["completed", "cancelled", "rejected", "reassigned"]),
        )
        .order_by(DispatchAssignment.created_at.desc())
        .first()
    )
    if active_assignment:
        status_map = {"accept": "accepted", "decline": "rejected", "reached": "on_scene"}
        new_st = status_map[body.action]
        prev_st = active_assignment.status
        active_assignment.status = new_st
        active_assignment.version += 1
        active_assignment.updated_at = now
        if new_st == "accepted":
            active_assignment.accepted_at = active_assignment.accepted_at or now
            active_assignment.acknowledged_at = active_assignment.acknowledged_at or now
        elif new_st == "on_scene":
            active_assignment.arrived_at = active_assignment.arrived_at or now
        elif new_st == "rejected":
            active_assignment.rejected_at = now
        db.add(
            DispatchStatusEvent(
                assignment_id=active_assignment.id,
                from_status=prev_st,
                to_status=new_st,
                actor_label=resp.name,
                reason="Updated via one-time responder link",
            )
        )
        _sync_responder_workload(db, resp)

    note_parts = [f"Responder {resp.name}: {body.action}"]
    if body.eta_minutes is not None:
        note_parts.append(f"ETA {body.eta_minutes}m")
    if body.note.strip():
        note_parts.append(body.note.strip())

    db.add(
        IncidentEvent(
            incident_id=inc.id,
            event_type=f"responder.{body.action}",
            actor_label=f"{resp.name} ({resp.team})",
            note=" · ".join(note_parts),
        )
    )
    db.commit()
    return {"dispatch_status": disp.status, "incident_status": inc.status}
