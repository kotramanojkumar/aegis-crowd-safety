"""Phase 3.4: Responder Mobile PWA APIs (scoped assignments, playbook execution, push subscriptions & offline sync)."""
from __future__ import annotations

import os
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
    PlaybookAuditEvent,
    PlaybookExecution,
    Responder,
    ResponderAvailability,
    ResponderCommunication,
    ResponderNotification,
    ResponderPushSubscription,
)
from .routes_auth import get_current_admin
from .routes_playbooks import VALID_ACTION_TRANSITIONS
from .routes_responders import VALID_DISPATCH_TRANSITIONS, _serialize_responder, _sync_responder_workload

router = APIRouter(prefix="/api/v1/pwa", tags=["responder-pwa"])


class PwaAssignmentActionBody(BaseModel):
    action: str = Field(pattern="^(acknowledged|accepted|rejected|en_route|on_scene|assisting|completed)$")
    reason: str = Field(default="", max_length=1000)
    expected_version: int | None = None


class PwaPlaybookStepBody(BaseModel):
    action_id: str
    status: str = Field(pattern="^(in_progress|completed|blocked|request_approval)$")
    reason: str = Field(default="", max_length=1000)
    expected_version: int | None = None


class PwaCommunicateBody(BaseModel):
    comm_type: str = Field(pattern="^(request_assistance|notify_supervisor|report_blocked|operational_note|request_reassignment)$")
    message: str = Field(min_length=2, max_length=1000)


class PwaAvailabilityBody(BaseModel):
    availability_status: str = Field(pattern="^(available|busy|unavailable|off_duty)$")
    reason: str = Field(default="", max_length=500)


class PushSubscribeBody(BaseModel):
    endpoint: str = Field(min_length=10, max_length=2000)
    p256dh: str = Field(default="", max_length=500)
    auth: str = Field(default="", max_length=500)


class SyncQueueItem(BaseModel):
    client_op_id: str = Field(min_length=1, max_length=64)
    kind: str = Field(pattern="^(assignment_action|communication|availability)$")
    assignment_id: str | None = None
    payload: dict = Field(default_factory=dict)


class PwaSyncBody(BaseModel):
    items: list[SyncQueueItem] = Field(default_factory=list, max_length=50)


def _resolve_responder_for_account(admin: AdminAccount, db: Session) -> Responder:
    resp = db.query(Responder).filter(Responder.account_username == admin.username, Responder.account_status == "active").first()
    if resp:
        return resp
    if getattr(admin, "email", ""):
        resp = db.query(Responder).filter(Responder.email == admin.email, Responder.account_status == "active").first()
        if resp:
            return resp
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="No active responder profile linked to this account",
    )


def _get_authorized_assignment(assignment_id: str, responder: Responder, db: Session) -> DispatchAssignment:
    a = db.query(DispatchAssignment).filter(DispatchAssignment.id == assignment_id).first()
    if not a:
        raise HTTPException(status_code=404, detail="Assignment not found")
    if a.responder_id != responder.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized for this assignment")
    return a


def _serialize_pwa_assignment(db: Session, a: DispatchAssignment) -> dict:
    inc = db.query(Incident).filter(Incident.id == a.incident_id).first()
    return {
        "id": a.id,
        "incident_id": a.incident_id,
        "incident_code": inc.code if inc else "",
        "incident_title": inc.title if inc else "",
        "incident_category": inc.incident_type if inc else "",
        "incident_severity": inc.severity if inc else "",
        "incident_summary": inc.summary if inc else "",
        "venue_id": a.venue_id,
        "zone_id": a.zone_id or (inc.zone_id if inc else None),
        "responsibility": a.responsibility,
        "required_role": a.required_role,
        "status": a.status,
        "rejection_reason": a.rejection_reason or "",
        "authorized_by": a.authorized_by or "",
        "version": int(a.version or 1),
        "dispatched_at": a.dispatched_at.isoformat() if a.dispatched_at else None,
        "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
        "accepted_at": a.accepted_at.isoformat() if a.accepted_at else None,
        "arrived_at": a.arrived_at.isoformat() if a.arrived_at else None,
        "completed_at": a.completed_at.isoformat() if a.completed_at else None,
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }


@router.get("/me")
def pwa_home(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    assignments = (
        db.query(DispatchAssignment)
        .filter(DispatchAssignment.responder_id == resp.id)
        .order_by(DispatchAssignment.created_at.desc())
        .limit(50)
        .all()
    )
    active_list = [a for a in assignments if a.status in ("dispatched", "acknowledged", "accepted", "en_route", "on_scene", "assisting")]
    pending_ack = [a for a in assignments if a.status == "dispatched"]

    notifs = (
        db.query(ResponderNotification)
        .filter(ResponderNotification.responder_id == resp.id)
        .order_by(ResponderNotification.created_at.desc())
        .limit(10)
        .all()
    )
    push_active = (
        db.query(ResponderPushSubscription)
        .filter(ResponderPushSubscription.responder_id == resp.id, ResponderPushSubscription.is_active.is_(True))
        .count()
    )
    return {
        "responder": _serialize_responder(resp),
        "active_assignment_count": len(active_list),
        "pending_acknowledgement_count": len(pending_ack),
        "priority_assignments": [_serialize_pwa_assignment(db, a) for a in active_list[:5]],
        "notifications": [
            {
                "id": n.id,
                "assignment_id": n.assignment_id,
                "delivery_status": n.delivery_status,
                "preview": f"Dispatch {(n.payload or {}).get('incident_code', '')} · {(n.payload or {}).get('severity', '').upper()}",
                "created_at": n.created_at.isoformat() if n.created_at else None,
            }
            for n in notifs
        ],
        "push": {
            "vapid_configured": bool(os.getenv("CS_VAPID_PUBLIC_KEY", "")),
            "vapid_public_key": os.getenv("CS_VAPID_PUBLIC_KEY", ""),
            "active_subscriptions": push_active,
        },
        "server_time": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/assignments")
def pwa_list_assignments(
    status_filter: str | None = None,
    severity: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    rows = (
        db.query(DispatchAssignment)
        .filter(DispatchAssignment.responder_id == resp.id)
        .order_by(DispatchAssignment.created_at.desc())
        .limit(100)
        .all()
    )
    items = [_serialize_pwa_assignment(db, a) for a in rows]
    if status_filter:
        items = [i for i in items if i["status"] == status_filter]
    if severity:
        items = [i for i in items if i["incident_severity"] == severity]
    return {"items": items}


@router.get("/assignments/{assignment_id}")
def pwa_assignment_detail(
    assignment_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    a = _get_authorized_assignment(assignment_id, resp, db)
    detail = _serialize_pwa_assignment(db, a)

    # Scoped playbook execution checklist (no template editing allowed)
    exe = (
        db.query(PlaybookExecution)
        .filter(PlaybookExecution.incident_id == a.incident_id, PlaybookExecution.status.in_(["active", "escalated", "completed"]))
        .order_by(PlaybookExecution.initiated_at.desc())
        .first()
    )
    detail["playbook_execution"] = None
    if exe:
        actions = sorted(exe.actions, key=lambda x: x.step_order)
        detail["playbook_execution"] = {
            "id": exe.id,
            "status": exe.status,
            "version": exe.version,
            "actions": [
                {
                    "id": act.id,
                    "step_order": act.step_order,
                    "title": act.title,
                    "instruction": act.instruction,
                    "responsible_role": act.responsible_role,
                    "requires_approval": bool(act.requires_approval),
                    "approval_status": act.approval_status,
                    "status": act.status,
                    "reason": act.reason or "",
                }
                for act in actions
            ],
        }

    comms = (
        db.query(ResponderCommunication)
        .filter(ResponderCommunication.assignment_id == a.id)
        .order_by(ResponderCommunication.created_at.desc())
        .limit(20)
        .all()
    )
    detail["communications"] = [
        {"id": c.id, "comm_type": c.comm_type, "message": c.message, "created_at": c.created_at.isoformat() if c.created_at else None}
        for c in comms
    ]
    detail["events"] = [
        {
            "id": ev.id,
            "from_status": ev.from_status,
            "to_status": ev.to_status,
            "actor_label": ev.actor_label,
            "reason": ev.reason,
            "created_at": ev.created_at.isoformat() if ev.created_at else None,
        }
        for ev in sorted(a.status_events, key=lambda x: x.created_at)
    ]
    return detail


def _apply_assignment_action(
    db: Session,
    a: DispatchAssignment,
    resp: Responder,
    actor: str,
    action: str,
    reason: str,
    expected_version: int | None,
) -> DispatchAssignment:
    if expected_version is not None and a.version != expected_version:
        raise HTTPException(status_code=409, detail=f"Stale assignment version (expected v{expected_version}, current v{a.version})")
    if action not in VALID_DISPATCH_TRANSITIONS.get(a.status, set()):
        raise HTTPException(status_code=422, detail=f"Invalid transition '{a.status}' -> '{action}'")
    if action == "rejected" and not reason.strip():
        raise HTTPException(status_code=422, detail="Rejection reason is required")

    now = datetime.now(timezone.utc)
    prev = a.status
    a.status = action
    a.version = int(a.version or 1) + 1
    a.updated_at = now
    if action == "acknowledged":
        a.acknowledged_at = now
    elif action == "accepted":
        if not a.acknowledged_at:
            a.acknowledged_at = now
        a.accepted_at = now
    elif action == "rejected":
        a.rejection_reason = reason.strip()
    elif action == "on_scene":
        a.arrived_at = now
    elif action == "completed":
        a.completed_at = now

    _sync_responder_workload(db, resp)
    db.add(DispatchStatusEvent(assignment_id=a.id, from_status=prev, to_status=action, actor_label=actor, reason=reason.strip()))
    db.add(DispatchAuditEvent(venue_id=a.venue_id, incident_id=a.incident_id, assignment_id=a.id, responder_id=resp.id, event_type=f"pwa.assignment_{action}", actor_label=actor, detail=f"{prev} -> {action}"))
    db.commit()
    db.refresh(a)
    return a


@router.post("/assignments/{assignment_id}/action")
def pwa_assignment_action(
    assignment_id: str,
    body: PwaAssignmentActionBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    a = _get_authorized_assignment(assignment_id, resp, db)
    updated = _apply_assignment_action(db, a, resp, admin.username, body.action, body.reason, body.expected_version)
    record_audit(db, actor=admin.username, action=f"pwa.assignment_{body.action}", target_type="dispatch_assignment", target_id=a.id, ip_address=request.client.host if request.client else "")
    return _serialize_pwa_assignment(db, updated)


@router.post("/assignments/{assignment_id}/playbook-step")
def pwa_playbook_step(
    assignment_id: str,
    body: PwaPlaybookStepBody,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    a = _get_authorized_assignment(assignment_id, resp, db)

    act = db.query(PlaybookActionExecution).filter(PlaybookActionExecution.id == body.action_id).first()
    if not act:
        raise HTTPException(status_code=404, detail="Playbook action not found")
    exe = db.query(PlaybookExecution).filter(PlaybookExecution.id == act.execution_id).first()
    if not exe or exe.incident_id != a.incident_id:
        raise HTTPException(status_code=403, detail="Playbook action does not belong to this assignment's incident")
    if body.expected_version is not None and exe.version != body.expected_version:
        raise HTTPException(status_code=409, detail="Concurrent playbook execution conflict")

    now = datetime.now(timezone.utc)
    if body.status == "request_approval":
        db.add(PlaybookAuditEvent(execution_id=exe.id, playbook_id=exe.playbook_id, venue_id=exe.venue_id, event_type="approval_requested", actor_label=admin.username, actor_role="responder", detail=f"Requested supervisor approval for step #{act.step_order}: {body.reason.strip()}"))
        db.commit()
        return {"status": act.status, "approval_status": act.approval_status, "execution_version": exe.version}

    if body.status not in VALID_ACTION_TRANSITIONS.get(act.status, set()):
        raise HTTPException(status_code=422, detail=f"Invalid step transition '{act.status}' -> '{body.status}'")
    if body.status == "blocked" and not body.reason.strip():
        raise HTTPException(status_code=422, detail="Reason is required when reporting a blocked step")
    if body.status == "completed" and act.requires_approval and act.approval_status != "approved":
        raise HTTPException(status_code=422, detail="Supervisor approval is required before completing this step")

    prev = act.status
    act.status = body.status
    if not act.acknowledged_at:
        act.acknowledged_at = now
        act.acknowledged_by = admin.username
    if body.status == "in_progress" and not act.started_at:
        act.started_at = now
    if body.status == "completed":
        act.completed_at = now
    if body.reason.strip():
        act.reason = body.reason.strip()
    act.assigned_user = admin.username
    act.updated_at = now
    exe.version = int(exe.version or 1) + 1

    all_actions = db.query(PlaybookActionExecution).filter(PlaybookActionExecution.execution_id == exe.id).all()
    if all_actions and all(x.status in ("completed", "skipped") for x in all_actions):
        exe.status = "completed"
        exe.completed_at = now

    db.add(PlaybookAuditEvent(execution_id=exe.id, playbook_id=exe.playbook_id, venue_id=exe.venue_id, event_type=f"pwa_step_{body.status}", actor_label=admin.username, actor_role="responder", detail=f"Step #{act.step_order}: {prev} -> {body.status}"))
    db.commit()
    return {"status": act.status, "approval_status": act.approval_status, "execution_version": exe.version}


@router.post("/assignments/{assignment_id}/communicate", status_code=status.HTTP_201_CREATED)
def pwa_communicate(
    assignment_id: str,
    body: PwaCommunicateBody,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    a = _get_authorized_assignment(assignment_id, resp, db)
    comm = ResponderCommunication(
        incident_id=a.incident_id,
        assignment_id=a.id,
        responder_id=resp.id,
        comm_type=body.comm_type,
        message=body.message.strip(),
    )
    db.add(comm)
    db.add(IncidentEvent(incident_id=a.incident_id, event_type=f"responder.{body.comm_type}", actor_label=resp.name, note=body.message.strip()))
    db.add(DispatchAuditEvent(venue_id=a.venue_id, incident_id=a.incident_id, assignment_id=a.id, responder_id=resp.id, event_type=f"pwa.{body.comm_type}", actor_label=admin.username, detail=body.message.strip()))
    db.commit()
    db.refresh(comm)
    return {"id": comm.id, "comm_type": comm.comm_type, "message": comm.message, "created_at": comm.created_at.isoformat()}


@router.post("/availability")
def pwa_update_availability(
    body: PwaAvailabilityBody,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    prev = resp.availability_status or "available"
    resp.availability_status = body.availability_status
    resp.available = body.availability_status == "available" and resp.account_status == "active"
    resp.updated_at = datetime.now(timezone.utc)
    db.add(ResponderAvailability(responder_id=resp.id, previous_status=prev, new_status=body.availability_status, is_override=False, reason=body.reason.strip(), changed_by=admin.username))
    db.commit()
    db.refresh(resp)
    return _serialize_responder(resp)


@router.get("/push/status")
def pwa_push_status(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    subs = db.query(ResponderPushSubscription).filter(ResponderPushSubscription.responder_id == resp.id, ResponderPushSubscription.is_active.is_(True)).all()
    return {
        "vapid_configured": bool(os.getenv("CS_VAPID_PUBLIC_KEY", "")),
        "vapid_public_key": os.getenv("CS_VAPID_PUBLIC_KEY", ""),
        "active_subscriptions": len(subs),
        "browser_permission_required": True,
        "delivery_implemented": False,
        "delivery_note": "Push subscriptions are stored, but server-side Web Push delivery is not configured in this build.",
    }


@router.post("/push/subscribe", status_code=status.HTTP_201_CREATED)
def pwa_push_subscribe(
    body: PushSubscribeBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    existing = db.query(ResponderPushSubscription).filter(ResponderPushSubscription.endpoint == body.endpoint).first()
    now = datetime.now(timezone.utc)
    if existing:
        existing.responder_id = resp.id
        existing.account_username = admin.username
        existing.p256dh = body.p256dh
        existing.auth = body.auth
        existing.is_active = True
        existing.expires_at = now + timedelta(days=30)
        db.commit()
        return {"id": existing.id, "subscribed": True}

    sub = ResponderPushSubscription(
        responder_id=resp.id,
        account_username=admin.username,
        endpoint=body.endpoint,
        p256dh=body.p256dh,
        auth=body.auth,
        user_agent=request.headers.get("user-agent", "")[:250],
        is_active=True,
        expires_at=now + timedelta(days=30),
    )
    db.add(sub)
    db.commit()
    db.refresh(sub)
    return {"id": sub.id, "subscribed": True}


@router.delete("/push/subscribe")
def pwa_push_unsubscribe(
    endpoint: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    resp = _resolve_responder_for_account(admin, db)
    sub = db.query(ResponderPushSubscription).filter(ResponderPushSubscription.endpoint == endpoint, ResponderPushSubscription.responder_id == resp.id).first()
    if sub:
        sub.is_active = False
        db.commit()
    return {"unsubscribed": True}


@router.post("/sync")
def pwa_sync_offline_queue(
    body: PwaSyncBody,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Revalidate and apply queued offline responder updates individually; never silently overwrite conflicts."""
    resp = _resolve_responder_for_account(admin, db)
    results = []
    for item in body.items:
        try:
            if item.kind == "assignment_action" and item.assignment_id:
                a = _get_authorized_assignment(item.assignment_id, resp, db)
                _apply_assignment_action(
                    db,
                    a,
                    resp,
                    admin.username,
                    str(item.payload.get("action", "")),
                    str(item.payload.get("reason", "")),
                    item.payload.get("expected_version"),
                )
                results.append({"client_op_id": item.client_op_id, "status": "applied", "version": a.version})
            elif item.kind == "communication" and item.assignment_id:
                a = _get_authorized_assignment(item.assignment_id, resp, db)
                comm = ResponderCommunication(
                    incident_id=a.incident_id,
                    assignment_id=a.id,
                    responder_id=resp.id,
                    comm_type=str(item.payload.get("comm_type", "operational_note")),
                    message=str(item.payload.get("message", "")).strip(),
                )
                db.add(comm)
                db.commit()
                results.append({"client_op_id": item.client_op_id, "status": "applied"})
            elif item.kind == "availability":
                new_st = str(item.payload.get("availability_status", ""))
                if new_st not in ("available", "busy", "unavailable", "off_duty"):
                    raise HTTPException(status_code=422, detail="Invalid availability status")
                resp.availability_status = new_st
                resp.available = new_st == "available"
                db.commit()
                results.append({"client_op_id": item.client_op_id, "status": "applied"})
            else:
                results.append({"client_op_id": item.client_op_id, "status": "rejected", "detail": "Unsupported operation"})
        except HTTPException as exc:
            db.rollback()
            status_label = "conflict" if exc.status_code == 409 else "rejected"
            results.append({"client_op_id": item.client_op_id, "status": status_label, "detail": exc.detail})
    return {"results": results}
