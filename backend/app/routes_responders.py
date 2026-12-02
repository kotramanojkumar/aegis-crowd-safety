"""Responder contacts, incident dispatch, and no-login token-gated response endpoints."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .db import get_db
from .models import AdminAccount, Incident, IncidentEvent, Responder, ResponderDispatch
from .notifications import dispatch_to_responder
from .routes_auth import get_current_admin

router = APIRouter(tags=["responders"])


class ResponderCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    team: str = Field(pattern="^(security|medical|fire|police)$")
    phone: str = Field(default="", max_length=32)
    email: str = Field(default="", max_length=120)
    telegram_chat_id: str = Field(default="", max_length=64)
    available: bool = True


class ResponderUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    team: str | None = Field(default=None, pattern="^(security|medical|fire|police)$")
    phone: str | None = None
    email: str | None = None
    telegram_chat_id: str | None = None
    available: bool | None = None


class DispatchRequest(BaseModel):
    responder_id: str | None = None
    team: str | None = Field(default=None, pattern="^(security|medical|fire|police)$")


class ResponderActionBody(BaseModel):
    action: str = Field(pattern="^(accept|decline|reached|note)$")
    eta_minutes: int | None = Field(default=None, ge=0, le=240)
    note: str = Field(default="", max_length=1000)
    lat: float | None = None
    lng: float | None = None


def _hash_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _serialize_responder(r: Responder) -> dict:
    return {
        "id": r.id,
        "name": r.name,
        "team": r.team,
        "phone": r.phone,
        "email": r.email,
        "telegram_chat_id": r.telegram_chat_id,
        "available": r.available,
    }


@router.get("/api/v1/responders")
def list_responders(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    return {"items": [_serialize_responder(r) for r in db.query(Responder).all()]}


@router.post("/api/v1/responders", status_code=status.HTTP_201_CREATED)
def create_responder(
    body: ResponderCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    r = Responder(**body.model_dump())
    db.add(r)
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
    r = db.query(Responder).filter(Responder.id == responder_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Responder not found")
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(r, k, v)
    db.commit()
    db.refresh(r)
    return _serialize_responder(r)


@router.delete("/api/v1/responders/{responder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_responder(
    responder_id: str,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> None:
    r = db.query(Responder).filter(Responder.id == responder_id).first()
    if not r:
        raise HTTPException(status_code=404, detail="Responder not found")
    db.delete(r)
    db.commit()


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
