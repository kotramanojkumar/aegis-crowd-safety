"""Alert Rules CRUD, Alerts workflow (ack/false-alarm/convert), and Media file serving."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .config import get_settings
from .db import get_db
from .models import AdminAccount, Alert, AlertRule, Camera, CameraGroup, Incident, IncidentEvent, Zone
from .rbac import assert_camera_access, assert_venue_access, resolve_scoped_camera_ids
from .routes_auth import get_current_admin
from .security import decode_token
from .vision_bridge import get_worker, sync_camera_geometry

router = APIRouter(prefix="/api/v1", tags=["rules-alerts"])


class RuleCreate(BaseModel):
    zone_id: str
    rule_type: str = Field(pattern="^(overcrowding|intrusion|dwell|abnormal_motion|fall|fight|abandoned_object|fire_smoke)$")
    severity: str = Field(default="warning", pattern="^(info|warning|critical)$")
    params: dict = Field(default_factory=dict)
    schedule_cron: dict = Field(default_factory=dict)
    cooldown_sec: int = Field(default=30, ge=1, le=3600)
    escalate_after_sec: int = Field(default=180, ge=0, le=86400)
    muted: bool = False


class RuleUpdate(BaseModel):
    severity: str | None = Field(default=None, pattern="^(info|warning|critical)$")
    cooldown_sec: int | None = Field(default=None, ge=1, le=3600)
    escalate_after_sec: int | None = Field(default=None, ge=0, le=86400)
    muted: bool | None = None
    params: dict | None = None


def _serialize_rule(r: AlertRule) -> dict:
    return {
        "id": r.id,
        "zone_id": r.zone_id,
        "rule_type": r.rule_type,
        "severity": r.severity,
        "params": r.params,
        "schedule_cron": r.schedule_cron,
        "cooldown_sec": r.cooldown_sec,
        "escalate_after_sec": r.escalate_after_sec,
        "muted": r.muted,
    }


PLAYBOOKS: dict[str, dict] = {
    "overcrowding": {
        "title": "Overcrowding Response Playbook",
        "steps": [
            "Verify crowd density on the live camera feed and check adjacent exit zones.",
            "Pause or throttle inbound entry at upstream gates.",
            "Dispatch nearest security responder to redirect flow toward lower-occupancy exits.",
        ],
    },
    "restricted_intrusion": {
        "title": "Restricted Zone Intrusion Playbook",
        "steps": [
            "Inspect the live camera feed to confirm unauthorized entry vs. maintenance staff.",
            "Dispatch security contact with the zone location and live status.",
            "Convert to an Incident if intrusion persists beyond 30 seconds.",
        ],
    },
    "danger_zone": {
        "title": "Danger Zone Safety Playbook",
        "steps": [
            "Immediately review live camera feed for hazard or crush proximity.",
            "Broadcast area clearance instruction and dispatch nearest responder.",
            "Escalate to Incident and log all clearance timestamps.",
        ],
    },
    "exit_congestion": {
        "title": "Emergency Exit Congestion Playbook",
        "steps": [
            "Confirm whether exit doors/corridors are unobstructed on camera.",
            "Open secondary egress routes and divert inbound crowd flow.",
            "Dispatch marshals to clear the exit bottleneck.",
        ],
    },
    "atzri_critical": {
        "title": "ATZRI Critical Risk Playbook",
        "steps": [
            "Inspect top contributing ATZRI factors (density, flow inconsistency, persistence).",
            "Trigger crowd diversion and dispatch field responder team.",
            "Monitor ATZRI trend until score recovers below 50 (MODERATE).",
        ],
    },
}


def compute_alert_priority(
    a: Alert,
    *,
    atzri_score: float = 0.0,
    zone_type: str = "normal",
    available_responders: int | None = None,
) -> tuple[int, str, list[str]]:
    """Transparent, explainable alert prioritization score (0-100) that never overrides operator judgment."""
    score = 0
    reasons: list[str] = []

    sev = (a.severity or "warning").lower()
    if sev == "critical":
        score += 40
        reasons.append("severity=critical (+40)")
    elif sev == "warning":
        score += 22
        reasons.append("severity=warning (+22)")
    else:
        score += 10
        reasons.append(f"severity={sev} (+10)")

    if atzri_score >= 75:
        score += 25
        reasons.append(f"ATZRI={atzri_score:.1f} CRITICAL (+25)")
    elif atzri_score >= 50:
        score += 15
        reasons.append(f"ATZRI={atzri_score:.1f} HIGH (+15)")
    elif atzri_score >= 25:
        score += 8
        reasons.append(f"ATZRI={atzri_score:.1f} MODERATE (+8)")

    if zone_type in ("restricted", "danger", "emergency"):
        score += 15
        reasons.append(f"zone_type={zone_type} (+15)")

    if a.status == "escalated":
        score += 10
        reasons.append("status=escalated (+10)")

    if a.created_at is not None:
        c_at = a.created_at if a.created_at.tzinfo else a.created_at.replace(tzinfo=timezone.utc)
        age_sec = max(0.0, (datetime.now(timezone.utc) - c_at).total_seconds())
        if age_sec >= 120.0 and a.status in ("open", "escalated"):
            score += 5
            reasons.append(f"unacked_duration={int(age_sec)}s (+5)")

    if available_responders is not None and available_responders == 0:
        score += 5
        reasons.append("zero_available_responders (+5)")

    score = max(0, min(100, score))
    band = "P1" if score >= 75 else ("P2" if score >= 50 else ("P3" if score >= 25 else "P4"))
    return score, band, reasons


def _serialize_alert(
    a: Alert,
    *,
    atzri_score: float = 0.0,
    zone_type: str = "normal",
    available_responders: int | None = None,
) -> dict:
    p_score, p_band, p_reasons = compute_alert_priority(
        a,
        atzri_score=atzri_score,
        zone_type=zone_type,
        available_responders=available_responders,
    )
    playbook = PLAYBOOKS.get(
        a.alert_type,
        {
            "title": "Standard Safety Verification Playbook",
            "steps": [
                "Inspect the attached camera evidence and live stream.",
                "Acknowledge the alert or mark as False Alarm if clear.",
                "Convert to an Incident if field response is required.",
            ],
        },
    )
    return {
        "id": a.id,
        "rule_id": a.rule_id,
        "camera_id": a.camera_id,
        "zone_id": a.zone_id,
        "alert_type": a.alert_type,
        "severity": a.severity,
        "status": a.status,
        "explanation": a.explanation,
        "measured_value": a.measured_value,
        "threshold_value": a.threshold_value,
        "snapshot_key": a.snapshot_key,
        "clip_key": a.clip_key,
        "priority_score": p_score,
        "priority_band": p_band,
        "priority_reasons": p_reasons,
        "playbook": playbook,
        "created_at": a.created_at.isoformat() if a.created_at else None,
        "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
    }


@router.get("/rules")
def list_rules(
    zone_id: str | None = None,
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    q = db.query(AlertRule)
    if cam_ids is not None:
        if not cam_ids:
            return {"items": []}
        allowed_zone_ids = [z_id for (z_id,) in db.query(Zone.id).filter(Zone.camera_id.in_(cam_ids)).all()]
        if not allowed_zone_ids:
            return {"items": []}
        q = q.filter(AlertRule.zone_id.in_(allowed_zone_ids))
    if zone_id:
        q = q.filter(AlertRule.zone_id == zone_id)
    return {"items": [_serialize_rule(r) for r in q.all()]}


@router.post("/rules", status_code=status.HTTP_201_CREATED)
def create_rule(
    body: RuleCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    zone = db.query(Zone).filter(Zone.id == body.zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail="Zone not found")
    assert_camera_access(db, admin, zone.camera_id)
    rule = AlertRule(**body.model_dump())
    db.add(rule)
    db.commit()
    db.refresh(rule)
    sync_camera_geometry(zone.camera_id, db)
    record_audit(
        db,
        actor=admin.username,
        action="rule.created",
        target_type="alert_rule",
        target_id=rule.id,
        details={"rule_type": rule.rule_type, "severity": rule.severity},
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_rule(rule)


@router.patch("/rules/{rule_id}")
def update_rule(
    rule_id: str,
    body: RuleUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    rule = db.query(AlertRule).filter(AlertRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    zone = db.query(Zone).filter(Zone.id == rule.zone_id).first()
    if zone:
        assert_camera_access(db, admin, zone.camera_id)
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(rule, k, v)
    db.commit()
    db.refresh(rule)
    zone = db.query(Zone).filter(Zone.id == rule.zone_id).first()
    if zone:
        sync_camera_geometry(zone.camera_id, db)
    return _serialize_rule(rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(
    rule_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> None:
    rule = db.query(AlertRule).filter(AlertRule.id == rule_id).first()
    if not rule:
        raise HTTPException(status_code=404, detail="Rule not found")
    zone = db.query(Zone).filter(Zone.id == rule.zone_id).first()
    if zone:
        assert_camera_access(db, admin, zone.camera_id)
    db.delete(rule)
    db.commit()
    if zone:
        sync_camera_geometry(zone.camera_id, db)


@router.get("/alerts")
def list_alerts(
    status_filter: str | None = Query(default=None, alias="status"),
    severity: str | None = None,
    camera_id: str | None = None,
    zone_id: str | None = None,
    venue_id: str | None = None,
    sort_by: str = Query(default="created_at", pattern="^(created_at|priority)$"),
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    from .models import Responder
    from .vision_bridge import get_live_telemetry

    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    if cam_ids is not None and not cam_ids:
        return {"items": []}
    q = db.query(Alert)
    if cam_ids is not None:
        q = q.filter(Alert.camera_id.in_(cam_ids))
    if status_filter:
        q = q.filter(Alert.status == status_filter)
    if severity:
        q = q.filter(Alert.severity == severity)
    if camera_id:
        q = q.filter(Alert.camera_id == camera_id)
    if zone_id:
        q = q.filter(Alert.zone_id == zone_id)
    rows = q.order_by(Alert.created_at.desc()).limit(100).all()

    live = get_live_telemetry(db, camera_ids=cam_ids)
    atzri_by_zone = {z.get("zone_id"): float(z.get("atzri_score", 0.0) or 0.0) for z in live.get("zones", [])}
    zone_ids = {a.zone_id for a in rows if a.zone_id}
    ztype_by_id = {z.id: z.zone_type for z in db.query(Zone).filter(Zone.id.in_(zone_ids)).all()} if zone_ids else {}
    avail_resp = db.query(Responder).filter(Responder.account_status == "active", Responder.availability_status == "available").count()

    items = [
        _serialize_alert(
            a,
            atzri_score=atzri_by_zone.get(a.zone_id, 0.0),
            zone_type=ztype_by_id.get(a.zone_id, "normal"),
            available_responders=avail_resp,
        )
        for a in rows
    ]
    if sort_by == "priority":
        items.sort(key=lambda x: (x["priority_score"], x["created_at"] or ""), reverse=True)
    return {"items": items}


@router.delete("/alerts")
def clear_alerts(
    request: Request,
    alert_type: str | None = Query(default=None),
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Clear stored alerts (optionally filtered by alert_type)."""
    cam_ids = resolve_scoped_camera_ids(db, admin, None)
    if cam_ids is not None and not cam_ids:
        return {"deleted": 0}
    q = db.query(Alert)
    if cam_ids is not None:
        q = q.filter(Alert.camera_id.in_(cam_ids))
    if alert_type:
        q = q.filter(Alert.alert_type == alert_type)
    deleted = q.delete(synchronize_session=False)
    db.commit()
    record_audit(
        db,
        actor=admin.username,
        action="alert.cleared",
        target_type="alert",
        target_id=alert_type or "all",
        ip_address=request.client.host if request.client else "",
    )
    return {"deleted": deleted}


class OvercrowdingTriggerBody(BaseModel):
    camera_id: str | None = None
    occupancy: int = Field(ge=0)
    threshold: int = Field(ge=1)


@router.post("/alerts/overcrowding", status_code=status.HTTP_201_CREATED)
def trigger_overcrowding_alert(
    body: OvercrowdingTriggerBody,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_id = body.camera_id
    if not cam_id:
        first_cam = db.query(Camera).first()
        cam_id = first_cam.id if first_cam else None

    alert = Alert(
        camera_id=cam_id,
        alert_type="overcrowding",
        severity="critical",
        status="open",
        explanation=f"Overcrowding: occupancy {body.occupancy} exceeded limit {body.threshold}",
        measured_value=float(body.occupancy),
        threshold_value=float(body.threshold),
        snapshot_key="",
        clip_key="",
    )
    db.add(alert)
    db.commit()
    db.refresh(alert)
    return _serialize_alert(alert)


@router.post("/alerts/{alert_id}/ack")
def ack_alert(
    alert_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.camera_id:
        assert_camera_access(db, admin, alert.camera_id)
    alert.status = "acknowledged"
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    record_audit(db, actor=admin.username, action="alert.acknowledged", target_type="alert", target_id=alert.id, ip_address=request.client.host if request.client else "")
    return _serialize_alert(alert)


@router.post("/alerts/{alert_id}/false-alarm")
def false_alarm_alert(
    alert_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.camera_id:
        assert_camera_access(db, admin, alert.camera_id)
    alert.status = "false_alarm"
    alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    record_audit(db, actor=admin.username, action="alert.false_alarm", target_type="alert", target_id=alert.id, ip_address=request.client.host if request.client else "")
    return _serialize_alert(alert)


@router.post("/alerts/{alert_id}/convert-incident", status_code=status.HTTP_201_CREATED)
def convert_alert_to_incident(
    alert_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    alert = db.query(Alert).filter(Alert.id == alert_id).first()
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    if alert.camera_id:
        assert_camera_access(db, admin, alert.camera_id)
    from .routes_incidents import create_or_correlate_incident_from_alert

    inc, _created = create_or_correlate_incident_from_alert(
        db,
        alert,
        actor=admin.username,
        contributing_factors=[f"converted_alert:{alert.id}", f"alert_type:{alert.alert_type}"],
        signal_freshness="live",
    )
    alert.status = "acknowledged"
    if not alert.acknowledged_at:
        alert.acknowledged_at = datetime.now(timezone.utc)
    db.commit()
    record_audit(db, actor=admin.username, action="alert.converted_incident", target_type="incident", target_id=inc.id, ip_address=request.client.host if request.client else "")
    return {"incident_id": inc.id, "code": inc.code, "status": inc.status}


@router.get("/media/{key:path}")
def get_media_file(
    key: str,
    token: str | None = Query(default=None),
    request: Request = None,
    db: Session = Depends(get_db),
):
    auth_header = request.headers.get("Authorization", "") if request else ""
    bearer = auth_header.removeprefix("Bearer ").strip() if auth_header.startswith("Bearer ") else token
    if not bearer:
        raise HTTPException(status_code=401, detail="Authentication required")
    tok_payload = decode_token(bearer, "access")
    admin = db.query(AdminAccount).filter(AdminAccount.username == tok_payload.get("sub")).first()
    if not admin or not getattr(admin, "is_active", True):
        raise HTTPException(status_code=401, detail="Account not found or inactive")

    base = Path(get_settings().media_dir).resolve()
    target = (base / key).resolve()
    if not str(target).startswith(str(base)):
        raise HTTPException(status_code=404, detail="Media file not found")
    rel_parts = target.relative_to(base).parts if target != base else ()
    if rel_parts and rel_parts[0] in {"snapshots", "clips", "uploads"}:
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="Camera media retrieval is disabled by the privacy policy",
        )
    if rel_parts and rel_parts[0] == "floorplans" and len(rel_parts) >= 2:
        grp = db.query(CameraGroup).filter(CameraGroup.floor_plan_image == f"floorplans/{rel_parts[1]}").first()
        if grp and grp.venue_id:
            assert_venue_access(db, admin, grp.venue_id)
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Media file not found")
    return FileResponse(target)
