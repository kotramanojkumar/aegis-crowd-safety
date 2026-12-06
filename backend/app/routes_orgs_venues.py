"""Phase 3.5: Organization, Multi-Venue, RBAC, User Invitation, Venue Switching & Audit APIs."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .db import get_db
from .models import (
    AdminAccount,
    AuditLog,
    Camera,
    CameraGroup,
    Incident,
    Organization,
    OrganizationMembership,
    Permission,
    Responder,
    Role,
    RolePermission,
    TeamVenueAssignment,
    UserInvitation,
    UserRoleAssignment,
    Venue,
    VenueMembership,
)
from .rbac import (
    assert_user_management_access,
    assert_venue_access,
    ensure_default_rbac,
    get_authorized_org_ids,
    get_authorized_venue_ids,
    get_effective_permissions,
    require_permission,
    resolve_effective_config,
)
from .routes_auth import get_current_admin
from .security import hash_password

router = APIRouter(prefix="/api/v1", tags=["orgs-venues-rbac"])


class OrgCreate(BaseModel):
    code: str = Field(min_length=2, max_length=48)
    name: str = Field(min_length=2, max_length=160)
    settings: dict = Field(default_factory=dict)


class OrgUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    status: str | None = Field(default=None, pattern="^(active|suspended)$")
    settings: dict | None = None


class VenueCreate(BaseModel):
    organization_id: str | None = None
    code: str = Field(default="", max_length=48)
    name: str = Field(min_length=2, max_length=120)
    venue_type: str = Field(default="hall", max_length=40)
    address: str = Field(default="", max_length=255)
    latitude: float | None = None
    longitude: float | None = None
    capacity: int = Field(default=500, ge=1)
    operating_status: str = Field(default="active", pattern="^(active|standby|maintenance|closed)$")
    settings: dict = Field(default_factory=dict)


class VenuePatch(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    venue_type: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=255)
    capacity: int | None = Field(default=None, ge=1)
    operating_status: str | None = Field(default=None, pattern="^(active|standby|maintenance|closed)$")
    settings: dict | None = None


class RolePermissionsUpdate(BaseModel):
    permissions: list[str]


class RoleAssignBody(BaseModel):
    user_id: str
    role_code: str
    organization_id: str | None = None
    venue_id: str | None = None


class InviteUserBody(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    full_name: str = Field(default="", max_length=120)
    role_code: str = Field(default="operator", max_length=48)
    organization_id: str | None = None
    venue_id: str | None = None
    expires_hours: int = Field(default=48, ge=1, le=720)


class AcceptInviteBody(BaseModel):
    token: str = Field(min_length=10)
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=8, max_length=128)


class TeamVenueBody(BaseModel):
    team_code: str = Field(min_length=2, max_length=48)
    venue_id: str


def _hash_invite(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _serialize_org(o: Organization) -> dict:
    return {
        "id": o.id,
        "code": o.code,
        "name": o.name,
        "status": o.status,
        "settings": o.settings or {},
        "created_by": o.created_by,
        "created_at": o.created_at.isoformat() if o.created_at else None,
    }


def _serialize_venue(v: Venue) -> dict:
    return {
        "id": v.id,
        "organization_id": v.organization_id,
        "code": v.code or "",
        "name": v.name,
        "venue_type": v.venue_type,
        "address": v.address,
        "latitude": v.latitude,
        "longitude": v.longitude,
        "capacity": int(v.capacity or 500),
        "operating_status": v.operating_status or "active",
        "settings": v.settings or {},
        "created_at": v.created_at.isoformat() if v.created_at else None,
    }


@router.get("/organizations")
def list_organizations(admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    require_permission(db, admin, "organization.read")
    allowed = get_authorized_org_ids(db, admin)
    q = db.query(Organization)
    if allowed is not None:
        q = q.filter(Organization.id.in_(allowed))
    return {"items": [_serialize_org(o) for o in q.order_by(Organization.name.asc()).all()]}


@router.post("/organizations", status_code=status.HTTP_201_CREATED)
def create_organization(
    body: OrgCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "organization.manage")
    code = body.code.strip().upper()
    if db.query(Organization).filter(Organization.code == code).first():
        raise HTTPException(status_code=409, detail="Organization code already exists")
    org = Organization(code=code, name=body.name.strip(), settings=body.settings, created_by=admin.username)
    db.add(org)
    db.flush()
    db.add(OrganizationMembership(organization_id=org.id, user_id=admin.id, role_code=admin.role))
    db.commit()
    db.refresh(org)
    record_audit(db, actor=admin.username, action="organization.created", target_type="organization", target_id=org.id, ip_address=request.client.host if request.client else "")
    return _serialize_org(org)


@router.patch("/organizations/{org_id}")
def update_organization(
    org_id: str,
    body: OrgUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "organization.manage")
    allowed = get_authorized_org_ids(db, admin)
    if allowed is not None and org_id not in allowed:
        raise HTTPException(status_code=403, detail="Cross-organization access denied")
    org = db.query(Organization).filter(Organization.id == org_id).first()
    if not org:
        raise HTTPException(status_code=404, detail="Organization not found")
    if body.name is not None:
        org.name = body.name.strip()
    if body.status is not None:
        org.status = body.status
    if body.settings is not None:
        org.settings = body.settings
    db.commit()
    db.refresh(org)
    record_audit(db, actor=admin.username, action="organization.updated", target_type="organization", target_id=org.id, ip_address=request.client.host if request.client else "")
    return _serialize_org(org)


@router.get("/organizations/{org_id}/members")
def list_org_members(org_id: str, admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    require_permission(db, admin, "users.read")
    allowed = get_authorized_org_ids(db, admin)
    if allowed is not None and org_id not in allowed:
        raise HTTPException(status_code=403, detail="Cross-organization access denied")
    members = db.query(OrganizationMembership).filter(OrganizationMembership.organization_id == org_id).all()
    items = []
    for m in members:
        u = db.query(AdminAccount).filter(AdminAccount.id == m.user_id).first()
        if u:
            items.append({"membership_id": m.id, "user_id": u.id, "username": u.username, "full_name": u.full_name, "role_code": m.role_code, "is_active": m.is_active})
    return {"items": items}


@router.get("/venues")
def list_venues(
    organization_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "venue.read")
    allowed_venues = get_authorized_venue_ids(db, admin)
    q = db.query(Venue)
    if allowed_venues is not None:
        q = q.filter(Venue.id.in_(allowed_venues))
    if organization_id:
        allowed_orgs = get_authorized_org_ids(db, admin)
        if allowed_orgs is not None and organization_id not in allowed_orgs:
            raise HTTPException(status_code=403, detail="Cross-organization access denied")
        q = q.filter(Venue.organization_id == organization_id)
    return {"items": [_serialize_venue(v) for v in q.order_by(Venue.name.asc()).all()]}


@router.post("/venues", status_code=status.HTTP_201_CREATED)
def create_venue(
    body: VenueCreate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "venue.create")
    if body.organization_id:
        allowed_orgs = get_authorized_org_ids(db, admin)
        if allowed_orgs is not None and body.organization_id not in allowed_orgs:
            raise HTTPException(status_code=403, detail="Cross-organization venue creation denied")
    v = Venue(
        organization_id=body.organization_id,
        code=(body.code or f"VEN-{uuid.uuid4().hex[:4].upper()}").strip().upper(),
        name=body.name.strip(),
        venue_type=body.venue_type,
        address=body.address.strip(),
        latitude=body.latitude,
        longitude=body.longitude,
        capacity=body.capacity,
        operating_status=body.operating_status,
        settings=body.settings,
    )
    db.add(v)
    db.flush()
    db.add(VenueMembership(venue_id=v.id, user_id=admin.id, role_code=admin.role))
    db.commit()
    db.refresh(v)
    record_audit(db, actor=admin.username, action="venue.created", target_type="venue", target_id=v.id, ip_address=request.client.host if request.client else "")
    return _serialize_venue(v)


@router.patch("/venues/{venue_id}")
def patch_venue(
    venue_id: str,
    body: VenuePatch,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "venue.manage", venue_id=venue_id)
    assert_venue_access(db, admin, venue_id)
    v = db.query(Venue).filter(Venue.id == venue_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Venue not found")
    for k, val in body.model_dump(exclude_none=True).items():
        setattr(v, k, val)
    db.commit()
    db.refresh(v)
    record_audit(db, actor=admin.username, action="venue.updated", target_type="venue", target_id=v.id, ip_address=request.client.host if request.client else "")
    return _serialize_venue(v)


def _venue_summary(db: Session, v: Venue) -> dict:
    groups = db.query(CameraGroup).filter(CameraGroup.venue_id == v.id).all()
    group_ids = [g.id for g in groups]
    cams = db.query(Camera).filter(Camera.group_id.in_(group_ids)).all() if group_ids else []
    active_incidents = db.query(Incident).filter(Incident.venue_id == v.id, Incident.status.notin_(["resolved", "closed"])).count()
    responders_avail = db.query(Responder).filter(Responder.venue_id == v.id, Responder.availability_status == "available").count()
    return {
        "venue": _serialize_venue(v),
        "cameras_total": len(cams),
        "cameras_online": sum(1 for c in cams if c.status == "online"),
        "active_incidents": active_incidents,
        "available_responders": responders_avail,
        "effective_config": resolve_effective_config(db, v.id),
    }


@router.get("/venues/compare")
def compare_venues(admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    require_permission(db, admin, "venue.read")
    allowed = get_authorized_venue_ids(db, admin)
    q = db.query(Venue)
    if allowed is not None:
        q = q.filter(Venue.id.in_(allowed))
    return {"items": [_venue_summary(db, v) for v in q.all()]}


@router.get("/venues/{venue_id}/overview")
def venue_overview(venue_id: str, admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    require_permission(db, admin, "venue.read", venue_id=venue_id)
    assert_venue_access(db, admin, venue_id)
    v = db.query(Venue).filter(Venue.id == venue_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Venue not found")
    return _venue_summary(db, v)


@router.post("/venues/{venue_id}/switch")
def switch_venue(
    venue_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    """Revalidate venue access on the server before switching active venue context."""
    assert_venue_access(db, admin, venue_id)
    v = db.query(Venue).filter(Venue.id == venue_id).first()
    if not v:
        raise HTTPException(status_code=404, detail="Venue not found")
    perms = sorted(get_effective_permissions(db, admin, venue_id=venue_id))
    record_audit(db, actor=admin.username, action="venue.switched", target_type="venue", target_id=venue_id, ip_address=request.client.host if request.client else "")
    return {
        "active_venue": _serialize_venue(v),
        "permissions": perms,
        "effective_config": resolve_effective_config(db, venue_id),
    }


@router.get("/rbac/roles")
def list_roles(admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    ensure_default_rbac(db)
    roles = db.query(Role).order_by(Role.name.asc()).all()
    items = []
    for r in roles:
        perms = [rp.permission_code for rp in db.query(RolePermission).filter(RolePermission.role_code == r.code).all()]
        items.append({"id": r.id, "code": r.code, "name": r.name, "description": r.description, "scope": r.scope, "permissions": sorted(perms)})
    return {"items": items}


@router.get("/rbac/permissions")
def list_permissions(admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    ensure_default_rbac(db)
    perms = db.query(Permission).order_by(Permission.code.asc()).all()
    return {"items": [{"code": p.code, "description": p.description} for p in perms]}


@router.put("/rbac/roles/{role_code}/permissions")
def update_role_permissions(
    role_code: str,
    body: RolePermissionsUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "roles.manage")
    role = db.query(Role).filter(Role.code == role_code).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role not found")
    db.query(RolePermission).filter(RolePermission.role_code == role_code).delete()
    for p in body.permissions:
        db.add(RolePermission(role_code=role_code, permission_code=p))
    db.commit()
    record_audit(db, actor=admin.username, action="rbac.permissions_updated", target_type="role", target_id=role_code, ip_address=request.client.host if request.client else "")
    return {"role_code": role_code, "permissions": sorted(body.permissions)}


@router.post("/rbac/assign", status_code=status.HTTP_201_CREATED)
def assign_user_role(
    body: RoleAssignBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "roles.manage")
    user = db.query(AdminAccount).filter(AdminAccount.id == body.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    assert_user_management_access(db, admin, user, new_role=body.role_code)
    if body.venue_id:
        assert_venue_access(db, admin, body.venue_id)

    assign = UserRoleAssignment(
        user_id=user.id,
        role_code=body.role_code,
        organization_id=body.organization_id,
        venue_id=body.venue_id,
        assigned_by=admin.username,
    )
    db.add(assign)
    if body.venue_id:
        db.add(VenueMembership(venue_id=body.venue_id, user_id=user.id, role_code=body.role_code))
    if body.organization_id:
        db.add(OrganizationMembership(organization_id=body.organization_id, user_id=user.id, role_code=body.role_code))
    db.commit()
    record_audit(db, actor=admin.username, action="rbac.role_assigned", target_type="user", target_id=user.id, details={"role": body.role_code, "venue_id": body.venue_id}, ip_address=request.client.host if request.client else "")
    return {"assigned": True, "user_id": user.id, "role_code": body.role_code, "venue_id": body.venue_id}


@router.post("/users/invite", status_code=status.HTTP_201_CREATED)
def invite_user(
    body: InviteUserBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "users.invite")
    if body.role_code == "super_admin" and getattr(admin, "role", "") != "super_admin":
        raise HTTPException(status_code=403, detail="Only Super Admin can invite super_admin")
    if body.role_code == "org_admin" and getattr(admin, "role", "") not in ("super_admin", "org_admin"):
        raise HTTPException(status_code=403, detail="Insufficient privileges to invite org_admin")
    if body.organization_id:
        allowed_orgs = get_authorized_org_ids(db, admin)
        if allowed_orgs is not None and body.organization_id not in allowed_orgs:
            raise HTTPException(status_code=403, detail="Cross-organization invitation denied")
    if body.venue_id:
        assert_venue_access(db, admin, body.venue_id)
    raw = f"inv_{secrets.token_urlsafe(24)}"
    inv = UserInvitation(
        email=body.email.strip().lower(),
        full_name=body.full_name.strip(),
        role_code=body.role_code,
        organization_id=body.organization_id,
        venue_id=body.venue_id,
        token_hash=_hash_invite(raw),
        status="pending",
        invited_by=admin.username,
        expires_at=datetime.now(timezone.utc) + timedelta(hours=body.expires_hours),
    )
    db.add(inv)
    db.commit()
    db.refresh(inv)
    record_audit(db, actor=admin.username, action="user.invited", target_type="invitation", target_id=inv.id, ip_address=request.client.host if request.client else "")
    return {"invitation_id": inv.id, "email": inv.email, "role_code": inv.role_code, "token": raw, "expires_at": inv.expires_at.isoformat()}


@router.post("/users/invitations/accept")
def accept_invitation(body: AcceptInviteBody, db: Session = Depends(get_db)) -> dict:
    inv = db.query(UserInvitation).filter(UserInvitation.token_hash == _hash_invite(body.token)).first()
    if not inv or inv.status != "pending":
        raise HTTPException(status_code=404, detail="Invalid or already used invitation")
    exp = inv.expires_at if inv.expires_at.tzinfo else inv.expires_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        inv.status = "expired"
        db.commit()
        raise HTTPException(status_code=401, detail="Invitation expired")
    if db.query(AdminAccount).filter(AdminAccount.username == body.username.strip()).first():
        raise HTTPException(status_code=409, detail="Username already exists")

    user = AdminAccount(
        username=body.username.strip(),
        full_name=inv.full_name,
        email=inv.email,
        accepted_terms=True,
        role=inv.role_code,
        organization_id=inv.organization_id,
        venue_id=inv.venue_id,
        is_active=True,
        password_hash=hash_password(body.password),
    )
    db.add(user)
    db.flush()
    if inv.venue_id:
        db.add(VenueMembership(venue_id=inv.venue_id, user_id=user.id, role_code=inv.role_code))
    if inv.organization_id:
        db.add(OrganizationMembership(organization_id=inv.organization_id, user_id=user.id, role_code=inv.role_code))
    inv.status = "accepted"
    db.commit()
    return {"username": user.username, "role": user.role, "venue_id": user.venue_id}


@router.post("/teams/assign-venue", status_code=status.HTTP_201_CREATED)
def assign_team_to_venue(
    body: TeamVenueBody,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "venue.manage", venue_id=body.venue_id)
    assert_venue_access(db, admin, body.venue_id)
    row = TeamVenueAssignment(team_code=body.team_code, venue_id=body.venue_id, assigned_by=admin.username)
    db.add(row)
    db.commit()
    return {"id": row.id, "team_code": row.team_code, "venue_id": row.venue_id}


@router.get("/audit/events")
def list_audit_events(
    limit: int = 100,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    require_permission(db, admin, "audit.read")
    q = db.query(AuditLog)
    # Non-super_admin users see only their own or scoped audit events
    if getattr(admin, "role", "operator") != "super_admin":
        q = q.filter(AuditLog.actor == admin.username)
    rows = q.order_by(AuditLog.created_at.desc()).limit(min(limit, 200)).all()
    return {
        "items": [
            {
                "id": r.id,
                "actor": r.actor,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "details": r.details,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@router.get("/config/effective")
def get_effective_configuration(
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    if venue_id:
        assert_venue_access(db, admin, venue_id)
    return resolve_effective_config(db, venue_id or getattr(admin, "venue_id", None))
