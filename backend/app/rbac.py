"""Phase 3.5: Role-Based Access Control (RBAC), Tenant/Venue Isolation & Configuration Inheritance."""
from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from .models import (
    AdminAccount,
    Organization,
    OrganizationMembership,
    Permission,
    Role,
    RolePermission,
    UserRoleAssignment,
    Venue,
    VenueMembership,
)

ALL_PERMISSIONS: list[tuple[str, str]] = [
    ("organization.read", "View organization profile and settings"),
    ("organization.manage", "Create and manage organizations"),
    ("venue.read", "View assigned venues"),
    ("venue.create", "Create new venues"),
    ("venue.manage", "Edit venue configuration and status"),
    ("users.read", "View user accounts and memberships"),
    ("users.invite", "Invite new users"),
    ("users.manage", "Activate, deactivate, and edit users"),
    ("roles.manage", "Manage roles and permission mappings"),
    ("cameras.read", "View cameras and streams"),
    ("cameras.manage", "Register, edit, and delete cameras"),
    ("incidents.read", "View incidents and timelines"),
    ("incidents.manage", "Create, update, escalate, and resolve incidents"),
    ("playbooks.read", "View response playbooks"),
    ("playbooks.manage", "Create, edit, and execute playbooks"),
    ("dispatch.read", "View responder directory and dispatches"),
    ("dispatch.manage", "Authorize and manage responder dispatches"),
    ("reports.read", "View analytics and export reports"),
    ("system.health.read", "View system health and diagnostics"),
    ("audit.read", "View scoped audit logs"),
]

DEFAULT_ROLES: list[dict] = [
    {"code": "super_admin", "name": "Super Admin", "scope": "platform", "description": "Full platform administrator"},
    {"code": "org_admin", "name": "Organization Admin", "scope": "organization", "description": "Manages organization venues, users, and policies"},
    {"code": "venue_admin", "name": "Venue Admin", "scope": "venue", "description": "Manages a specific venue's cameras, teams, and operations"},
    {"code": "ops_manager", "name": "Operations Manager", "scope": "venue", "description": "Manages incidents, playbooks, and dispatch"},
    {"code": "security_supervisor", "name": "Security Supervisor", "scope": "venue", "description": "Approves playbook steps and authorizes dispatches"},
    {"code": "operator", "name": "Operator", "scope": "venue", "description": "Control room operator"},
    {"code": "technical_operator", "name": "Technical Operator", "scope": "venue", "description": "Camera and system health operator"},
    {"code": "medical_responder", "name": "Medical Responder", "scope": "venue", "description": "Medical field responder"},
    {"code": "responder", "name": "Responder", "scope": "venue", "description": "Field responder (mobile PWA)"},
]

ALL_PERM_CODES = [p[0] for p in ALL_PERMISSIONS]

DEFAULT_ROLE_PERMISSIONS: dict[str, list[str]] = {
    "super_admin": ALL_PERM_CODES,
    "org_admin": [p for p in ALL_PERM_CODES if p != "organization.manage"],
    "venue_admin": [
        "organization.read", "venue.read", "venue.manage", "users.read", "users.invite", "users.manage",
        "cameras.read", "cameras.manage", "incidents.read", "incidents.manage",
        "playbooks.read", "playbooks.manage", "dispatch.read", "dispatch.manage",
        "reports.read", "system.health.read", "audit.read",
    ],
    "ops_manager": [
        "venue.read", "cameras.read", "incidents.read", "incidents.manage",
        "playbooks.read", "playbooks.manage", "dispatch.read", "dispatch.manage",
        "reports.read", "system.health.read",
    ],
    "security_supervisor": [
        "venue.read", "cameras.read", "incidents.read", "incidents.manage",
        "playbooks.read", "playbooks.manage", "dispatch.read", "dispatch.manage", "reports.read",
    ],
    "operator": [
        "venue.read", "cameras.read", "cameras.manage", "incidents.read", "incidents.manage",
        "playbooks.read", "playbooks.manage", "dispatch.read", "dispatch.manage",
        "reports.read", "system.health.read",
    ],
    "technical_operator": [
        "venue.read", "cameras.read", "cameras.manage", "incidents.read", "playbooks.read", "system.health.read",
    ],
    "medical_responder": ["venue.read", "incidents.read", "playbooks.read", "dispatch.read"],
    "responder": ["venue.read", "incidents.read", "playbooks.read", "dispatch.read"],
}


def ensure_default_rbac(db: Session) -> None:
    changed = False
    for code, desc in ALL_PERMISSIONS:
        if not db.query(Permission).filter(Permission.code == code).first():
            db.add(Permission(code=code, description=desc))
            changed = True
    for r in DEFAULT_ROLES:
        if not db.query(Role).filter(Role.code == r["code"]).first():
            db.add(Role(**r, is_system=True))
            changed = True
    db.flush()
    for role_code, perms in DEFAULT_ROLE_PERMISSIONS.items():
        existing = {
            rp.permission_code
            for rp in db.query(RolePermission).filter(RolePermission.role_code == role_code).all()
        }
        for p in perms:
            if p not in existing:
                db.add(RolePermission(role_code=role_code, permission_code=p))
                changed = True
    if changed:
        db.commit()


def get_effective_permissions(db: Session, admin: AdminAccount, venue_id: str | None = None) -> set[str]:
    ensure_default_rbac(db)
    role_codes = {getattr(admin, "role", "operator")}

    assignments = db.query(UserRoleAssignment).filter(UserRoleAssignment.user_id == admin.id).all()
    for a in assignments:
        if a.venue_id is None or venue_id is None or a.venue_id == venue_id:
            role_codes.add(a.role_code)

    if "super_admin" in role_codes:
        return set(ALL_PERM_CODES)

    perms: set[str] = set()
    rows = db.query(RolePermission).filter(RolePermission.role_code.in_(role_codes)).all()
    for r in rows:
        perms.add(r.permission_code)
    return perms


def require_permission(db: Session, admin: AdminAccount, permission_code: str, venue_id: str | None = None) -> None:
    perms = get_effective_permissions(db, admin, venue_id=venue_id)
    if permission_code not in perms:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Missing required permission: {permission_code}",
        )


def get_authorized_org_ids(db: Session, admin: AdminAccount) -> set[str] | None:
    if getattr(admin, "role", "operator") == "super_admin":
        return None
    org_ids: set[str] = set()
    if getattr(admin, "organization_id", None):
        org_ids.add(admin.organization_id)
    for m in db.query(OrganizationMembership).filter(OrganizationMembership.user_id == admin.id, OrganizationMembership.is_active.is_(True)).all():
        org_ids.add(m.organization_id)
    return org_ids


def get_authorized_venue_ids(db: Session, admin: AdminAccount) -> set[str] | None:
    if getattr(admin, "role", "operator") == "super_admin":
        return None
    venue_ids: set[str] = set()
    if getattr(admin, "venue_id", None):
        venue_ids.add(admin.venue_id)
    for m in db.query(VenueMembership).filter(VenueMembership.user_id == admin.id, VenueMembership.is_active.is_(True)).all():
        venue_ids.add(m.venue_id)
    # Org admins inherit all venues in their authorized organizations
    org_ids = get_authorized_org_ids(db, admin)
    if org_ids and getattr(admin, "role", "") == "org_admin":
        for v in db.query(Venue).filter(Venue.organization_id.in_(org_ids)).all():
            venue_ids.add(v.id)
    return venue_ids


def assert_venue_access(db: Session, admin: AdminAccount, venue_id: str | None) -> None:
    if not venue_id:
        return
    allowed = get_authorized_venue_ids(db, admin)
    if allowed is not None and venue_id not in allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Cross-venue access denied")


def resolve_effective_config(db: Session, venue_id: str | None) -> dict:
    """Configuration inheritance: Platform defaults -> Organization defaults -> Venue overrides."""
    effective = {
        "default_density_limit": 3.5,
        "escalation_minutes": 5,
        "blur_faces": False,
        "retention_days": 14,
        "source_chain": ["platform_defaults"],
    }
    if not venue_id:
        return effective
    venue = db.query(Venue).filter(Venue.id == venue_id).first()
    if not venue:
        return effective
    if venue.organization_id:
        org = db.query(Organization).filter(Organization.id == venue.organization_id).first()
        if org and isinstance(org.settings, dict):
            for k, val in org.settings.items():
                if k in effective and val is not None:
                    effective[k] = val
            effective["source_chain"].append(f"org:{org.code}")
    if isinstance(venue.settings, dict):
        for k, val in venue.settings.items():
            if k in effective and val is not None:
                effective[k] = val
        effective["source_chain"].append(f"venue:{venue.id}")
    return effective
