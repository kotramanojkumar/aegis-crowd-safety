"""Single-administrator authentication, first-run setup, refresh, and optional TOTP 2FA."""
from __future__ import annotations

from datetime import datetime, timezone
import pyotp
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .config import get_settings
from .db import get_db
from .models import AdminAccount, VenueSettings
from .security import (
    check_login_rate_limit,
    create_token,
    decode_token,
    decrypt_secret,
    encrypt_secret,
    generate_totp_secret,
    hash_password,
    reset_login_rate_limit,
    revoke_token_jti,
    verify_password,
    verify_totp,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
bearer_scheme = HTTPBearer(auto_error=False)


import re

class SetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=10, max_length=128)
    venue_name: str = Field(default="Primary Venue", min_length=2, max_length=120)


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=5, max_length=254)
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=6, max_length=128)
    accept_terms: bool


_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginRequest(BaseModel):
    username: str
    password: str
    totp_code: str | None = None


class TotpVerifyRequest(BaseModel):
    code: str = Field(min_length=6, max_length=8)


def get_current_admin(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AdminAccount:
    if not creds:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing bearer token")
    payload = decode_token(creds.credentials, "access")
    admin = db.query(AdminAccount).filter(AdminAccount.username == payload["sub"]).first()
    if not admin or not getattr(admin, "is_active", True):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin account not found or inactive")
    return admin


ADMIN_DIAGNOSTIC_ROLES = {"super_admin"}


def require_diagnostic_admin(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> AdminAccount:
    """Explicit authorization check restricting global diagnostics to platform super_admin."""
    from .rbac import require_permission

    if getattr(admin, "role", "operator") not in ADMIN_DIAGNOSTIC_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Platform Super Admin privileges required for global pipeline diagnostics",
        )
    require_permission(db, admin, "system.health.read")
    return admin


def _set_refresh_cookie(response: Response, username: str) -> None:
    settings = get_settings()
    refresh_token = create_token(username, "refresh", settings.refresh_token_ttl_sec)
    response.set_cookie(
        key="cs_refresh",
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.refresh_token_ttl_sec,
        path="/api/v1/auth",
    )


@router.get("/status")
def auth_status(db: Session = Depends(get_db)) -> dict:
    admin = db.query(AdminAccount).first()
    return {
        "initialized": admin is not None,
        "totp_required": bool(admin and admin.totp_enabled),
    }


@router.post("/setup", status_code=status.HTTP_201_CREATED)
def first_run_setup(body: SetupRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    if db.query(AdminAccount).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Administrator already initialized")

    admin = AdminAccount(
        username=body.username.strip(),
        password_hash=hash_password(body.password),
        role="super_admin",
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(admin)

    venue = db.query(VenueSettings).filter(VenueSettings.id == 1).first()
    if not venue:
        venue = VenueSettings(id=1, venue_name=body.venue_name.strip())
        db.add(venue)
    else:
        venue.venue_name = body.venue_name.strip()

    db.commit()
    settings = get_settings()
    access = create_token(admin.username, "access", settings.access_token_ttl_sec)
    _set_refresh_cookie(response, admin.username)

    client_ip = request.client.host if request.client else ""
    record_audit(db, actor=admin.username, action="auth.setup", target_type="admin", target_id=admin.id, ip_address=client_ip)
    return {
        "username": admin.username,
        "venue_name": venue.venue_name,
        "access_token": access,
        "token_type": "bearer",
    }


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_account(body: RegisterRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    full_name = body.full_name.strip()
    email = body.email.strip().lower()
    uname = body.username.strip()

    if len(full_name) < 2:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Full name is required")
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Valid email address is required")
    if len(uname) < 3:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Username must be at least 3 characters")
    if not body.accept_terms:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="You must accept the Terms and Conditions")

    if db.query(AdminAccount).filter(AdminAccount.username == uname).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists")
    if db.query(AdminAccount).filter(AdminAccount.email == email).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    admin = AdminAccount(
        username=uname,
        full_name=full_name,
        email=email,
        accepted_terms=True,
        role="operator",
        is_active=True,
        last_login_at=datetime.now(timezone.utc),
        password_hash=hash_password(body.password),
    )
    db.add(admin)

    venue = db.query(VenueSettings).filter(VenueSettings.id == 1).first()
    if not venue:
        venue = VenueSettings(id=1, venue_name="Primary Venue")
        db.add(venue)

    db.commit()
    settings = get_settings()
    access = create_token(admin.username, "access", settings.access_token_ttl_sec)
    _set_refresh_cookie(response, admin.username)

    client_ip = request.client.host if request.client else ""
    record_audit(db, actor=admin.username, action="auth.register", target_type="admin", target_id=admin.id, ip_address=client_ip)
    return {
        "username": admin.username,
        "full_name": admin.full_name,
        "email": admin.email,
        "venue_name": venue.venue_name,
        "access_token": access,
        "token_type": "bearer",
    }


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response, db: Session = Depends(get_db)) -> dict:
    client_ip = request.client.host if request.client else "unknown"
    check_login_rate_limit(client_ip)

    admin = db.query(AdminAccount).filter(AdminAccount.username == body.username.strip()).first()
    if not admin or not verify_password(body.password, admin.password_hash):
        record_audit(db, actor=body.username.strip() or "unknown", action="auth.login_failed", target_type="admin", target_id="", ip_address=client_ip)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    if not getattr(admin, "is_active", True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")

    if admin.totp_enabled:
        if not body.totp_code:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="TOTP code required")
        secret = decrypt_secret(admin.totp_secret_enc)
        if not verify_totp(secret, body.totp_code.strip()):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid TOTP code")

    reset_login_rate_limit(client_ip)
    admin.last_login_at = datetime.now(timezone.utc)
    db.commit()
    settings = get_settings()
    access = create_token(admin.username, "access", settings.access_token_ttl_sec)
    _set_refresh_cookie(response, admin.username)
    record_audit(db, actor=admin.username, action="auth.login", target_type="admin", target_id=admin.id, ip_address=client_ip)
    return {
        "access_token": access,
        "token_type": "bearer",
        "expires_in": settings.access_token_ttl_sec,
        "username": admin.username,
        "role": admin.role,
    }


@router.post("/refresh")
def refresh_token(cs_refresh: str | None = Cookie(default=None), db: Session = Depends(get_db)) -> dict:
    if not cs_refresh:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing refresh cookie")
    payload = decode_token(cs_refresh, "refresh")
    admin = db.query(AdminAccount).filter(AdminAccount.username == payload["sub"]).first()
    if not admin:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin account not found")
    settings = get_settings()
    access = create_token(admin.username, "access", settings.access_token_ttl_sec)
    return {
        "access_token": access,
        "token_type": "bearer",
        "expires_in": settings.access_token_ttl_sec,
        "username": admin.username,
    }


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    if creds:
        try:
            payload = decode_token(creds.credentials, "access")
            revoke_token_jti(payload.get("jti", ""), payload.get("exp"))
        except Exception:
            pass
    response.delete_cookie("cs_refresh", path="/api/v1/auth")
    client_ip = request.client.host if request.client else ""
    record_audit(db, actor=admin.username, action="auth.logout", target_type="admin", target_id=admin.id, ip_address=client_ip)
    return {"status": "logged_out"}


@router.post("/totp/setup")
def totp_setup(admin: AdminAccount = Depends(get_current_admin), db: Session = Depends(get_db)) -> dict:
    secret = generate_totp_secret()
    admin.totp_secret_enc = encrypt_secret(secret)
    admin.totp_enabled = False
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=admin.username, issuer_name="CrowdMonitoringSystem")
    return {"secret": secret, "provisioning_uri": uri}


@router.post("/totp/verify")
def totp_verify(
    body: TotpVerifyRequest,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    if not admin.totp_secret_enc:
        raise HTTPException(status_code=400, detail="Run TOTP setup first")
    secret = decrypt_secret(admin.totp_secret_enc)
    if not verify_totp(secret, body.code.strip()):
        raise HTTPException(status_code=400, detail="Invalid TOTP code")
    admin.totp_enabled = True
    db.commit()
    client_ip = request.client.host if request.client else ""
    record_audit(db, actor=admin.username, action="auth.totp_enabled", target_type="admin", target_id=admin.id, ip_address=client_ip)
    return {"totp_enabled": True}


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    email: str | None = Field(default=None, min_length=5, max_length=254)


class UserRoleUpdateRequest(BaseModel):
    role: str | None = Field(default=None, pattern="^(super_admin|venue_admin|operator|supervisor)$")
    is_active: bool | None = None


def _serialize_user(u: AdminAccount) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "full_name": getattr(u, "full_name", "") or "",
        "email": getattr(u, "email", "") or "",
        "role": getattr(u, "role", "operator") or "operator",
        "is_active": bool(getattr(u, "is_active", True)),
        "totp_enabled": bool(u.totp_enabled),
        "created_at": u.created_at.isoformat() if u.created_at else None,
        "last_login_at": u.last_login_at.isoformat() if getattr(u, "last_login_at", None) else None,
    }


@router.get("/me")
def get_my_profile(admin: AdminAccount = Depends(get_current_admin)) -> dict:
    return _serialize_user(admin)


@router.patch("/me")
def update_my_profile(
    body: ProfileUpdateRequest,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    if body.full_name is not None:
        fn = body.full_name.strip()
        if len(fn) < 2:
            raise HTTPException(status_code=422, detail="Full name must be at least 2 characters")
        admin.full_name = fn
    if body.email is not None:
        em = body.email.strip().lower()
        if not _EMAIL_RE.match(em):
            raise HTTPException(status_code=422, detail="Valid email address is required")
        existing = db.query(AdminAccount).filter(AdminAccount.email == em, AdminAccount.id != admin.id).first()
        if existing is not None:
            raise HTTPException(status_code=409, detail="Email already registered")
        admin.email = em
    db.commit()
    db.refresh(admin)
    record_audit(
        db,
        actor=admin.username,
        action="auth.profile_updated",
        target_type="admin",
        target_id=admin.id,
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_user(admin)


@router.get("/users")
def list_users(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    from .rbac import filter_visible_users

    rows = db.query(AdminAccount).order_by(AdminAccount.created_at.asc()).all()
    scoped = filter_visible_users(db, admin, rows)
    return {"items": [_serialize_user(u) for u in scoped]}


@router.patch("/users/{user_id}")
def update_user_role(
    user_id: str,
    body: UserRoleUpdateRequest,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    from .rbac import assert_user_management_access

    target = db.query(AdminAccount).filter(AdminAccount.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    assert_user_management_access(db, admin, target, new_role=body.role)
    if body.role is not None:
        target.role = body.role
    if body.is_active is not None:
        if target.id == admin.id and not body.is_active:
            raise HTTPException(status_code=400, detail="Cannot disable your own active account")
        target.is_active = body.is_active
    db.commit()
    db.refresh(target)
    record_audit(
        db,
        actor=admin.username,
        action="auth.user_updated",
        target_type="admin",
        target_id=target.id,
        details={"role": target.role, "is_active": target.is_active},
        ip_address=request.client.host if request.client else "",
    )
    return _serialize_user(target)
