"""Single-administrator authentication, first-run setup, refresh, and optional TOTP 2FA."""
from __future__ import annotations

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
    verify_password,
    verify_totp,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
bearer_scheme = HTTPBearer(auto_error=False)


import re

class SetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=10, max_length=128)
    venue_name: str = Field(default="CrowdSafety Venue", min_length=2, max_length=120)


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
    if not admin:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Admin account not found")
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

    admin = AdminAccount(username=body.username.strip(), password_hash=hash_password(body.password))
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
        password_hash=hash_password(body.password),
    )
    db.add(admin)

    venue = db.query(VenueSettings).filter(VenueSettings.id == 1).first()
    if not venue:
        venue = VenueSettings(id=1, venue_name="CrowdGuard AI Venue")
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
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")

    if admin.totp_enabled:
        if not body.totp_code:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="TOTP code required")
        secret = decrypt_secret(admin.totp_secret_enc)
        if not verify_totp(secret, body.totp_code.strip()):
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid TOTP code")

    reset_login_rate_limit(client_ip)
    settings = get_settings()
    access = create_token(admin.username, "access", settings.access_token_ttl_sec)
    _set_refresh_cookie(response, admin.username)
    record_audit(db, actor=admin.username, action="auth.login", target_type="admin", target_id=admin.id, ip_address=client_ip)
    return {
        "access_token": access,
        "token_type": "bearer",
        "expires_in": settings.access_token_ttl_sec,
        "username": admin.username,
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
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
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
    uri = pyotp.TOTP(secret).provisioning_uri(name=admin.username, issuer_name="CrowdSafety")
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
