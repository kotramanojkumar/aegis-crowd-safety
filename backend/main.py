"""FastAPI application entrypoint for Aegis Crowd Safety."""

from __future__ import annotations

import os
from dataclasses import dataclass

from fastapi import Depends, FastAPI, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware

from backend.auth import (
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from backend.config import get_settings
from backend.contracts import LoginRequest, Role, TokenResponse, UserClaims
from backend.middleware import SecurityHeadersMiddleware, SlidingWindowRateLimiter
from backend.pairing import router as pairing_router
from backend.routes import (
    analytics_router,
    cameras_router,
    incidents_router,
    responders_router,
    zones_router,
)
from backend.routes.calibration import router as calibration_router
from backend.routes.dispatch import router as dispatch_router
from backend.telemetry_ingest import router as telemetry_router
from backend.ws import router as ws_router


@dataclass(frozen=True)
class UserRecord:
    """In-memory user record for authentication and RBAC."""

    user_id: str
    username: str
    role: Role
    password_hash: str


_USER_STORE: dict[str, UserRecord] = {}

_DEV_SEED_USERS: tuple[tuple[str, str, Role, str, str], ...] = (
    (
        "00000000-0000-0000-0000-000000000001",
        "admin",
        Role.admin,
        "AEGIS_DEV_ADMIN_PASSWORD",
        "dev-admin-pass",
    ),
    (
        "00000000-0000-0000-0000-000000000002",
        "supervisor",
        Role.supervisor,
        "AEGIS_DEV_SUPERVISOR_PASSWORD",
        "dev-supervisor-pass",
    ),
    (
        "00000000-0000-0000-0000-000000000003",
        "security",
        Role.security,
        "AEGIS_DEV_SECURITY_PASSWORD",
        "dev-security-pass",
    ),
    (
        "00000000-0000-0000-0000-000000000004",
        "medical",
        Role.medical,
        "AEGIS_DEV_MEDICAL_PASSWORD",
        "dev-medical-pass",
    ),
    (
        "00000000-0000-0000-0000-000000000005",
        "volunteer",
        Role.volunteer,
        "AEGIS_DEV_VOLUNTEER_PASSWORD",
        "dev-volunteer-pass",
    ),
)


def register_user(
    *,
    user_id: str,
    username: str,
    password: str,
    role: Role,
) -> UserRecord:
    """Register or update a user in the in-memory store."""
    record = UserRecord(
        user_id=user_id,
        username=username,
        role=role,
        password_hash=hash_password(password),
    )
    _USER_STORE[username] = record
    return record


def _ensure_dev_seed_users() -> None:
    """Seed dev-only users for all 5 roles when not running in production."""
    settings = get_settings()
    if settings.environment.lower() == "production":
        return
    for user_id, username, role, env_var, default_pw in _DEV_SEED_USERS:
        if username not in _USER_STORE:
            register_user(
                user_id=user_id,
                username=username,
                password=os.getenv(env_var, default_pw),
                role=role,
            )


app = FastAPI(title="Aegis Crowd Safety API", version="0.3.0")

app.add_middleware(SlidingWindowRateLimiter)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://localhost:5174",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(pairing_router)
app.include_router(telemetry_router)
app.include_router(zones_router)
app.include_router(cameras_router)
app.include_router(calibration_router)
app.include_router(incidents_router)
app.include_router(dispatch_router)
app.include_router(responders_router)
app.include_router(analytics_router)
app.include_router(ws_router)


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
