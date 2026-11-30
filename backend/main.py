"""FastAPI application entrypoint for Aegis Crowd Safety."""

from __future__ import annotations

import os
from dataclasses import dataclass

from fastapi import Depends, FastAPI, HTTPException, status

from backend.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from backend.config import get_settings
from backend.contracts import LoginRequest, Role, TokenResponse, UserClaims
from backend.pairing import router as pairing_router
from backend.telemetry_ingest import router as telemetry_router


@dataclass(frozen=True)
class UserRecord:
    """In-memory user record used in Phase 1 before DB repository wiring."""

    user_id: str
    username: str
    role: Role
    password_hash: str


_USER_STORE: dict[str, UserRecord] = {}


def register_user(
    *,
    user_id: str,
    username: str,
    password: str,
    role: Role,
) -> UserRecord:
    """Register or update a user in the Phase 1 in-memory store."""
    record = UserRecord(
        user_id=user_id,
        username=username,
        role=role,
        password_hash=hash_password(password),
    )
    _USER_STORE[username] = record
    return record


def _ensure_dev_seed_users() -> None:
    """Seed dev-only users when not running in production."""
    settings = get_settings()
    if settings.environment.lower() == "production":
        return
    if "admin" not in _USER_STORE:
        dev_admin_pw = os.getenv("AEGIS_DEV_ADMIN_PASSWORD", "dev-admin-pass")
        register_user(
            user_id="00000000-0000-0000-0000-000000000001",
            username="admin",
            password=dev_admin_pw,
            role=Role.admin,
        )


app = FastAPI(title="Aegis Crowd Safety API", version="0.1.0")
app.include_router(pairing_router)
app.include_router(telemetry_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Liveness health check endpoint."""
    return {"status": "ok", "service": "aegis-backend"}


@app.post("/api/v1/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest) -> TokenResponse:
    """Authenticate user credentials and return a signed HS256 JWT."""
    _ensure_dev_seed_users()
    user = _USER_STORE.get(payload.username)
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    settings = get_settings()
    token = create_access_token(
        sub=user.user_id,
        username=user.username,
        role=user.role,
    )
    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_expires_seconds,
    )


@app.get("/api/v1/auth/me", response_model=UserClaims)
def auth_me(current_user: UserClaims = Depends(get_current_user)) -> UserClaims:
    """Return claims for the currently authenticated user."""
    return current_user


@app.get("/api/v1/admin/ping")
def admin_ping(
    current_user: UserClaims = Depends(require_roles(Role.admin)),
) -> dict[str, str]:
    """Admin-only RBAC verification endpoint."""
    return {"status": "ok", "admin": current_user.username}
