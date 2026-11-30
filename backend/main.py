"""FastAPI application entrypoint for Aegis Crowd Safety."""

from __future__ import annotations

import os
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field
from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware

from backend.auth import (
    AUTH_COOKIE_NAME,
    create_access_token,
    get_current_user,
    hash_password,
    require_roles,
    verify_password,
)
from backend.config import get_settings
from backend.contracts import LoginRequest, Role, TokenResponse, UserClaims
from backend.database import get_database_backend_name, get_repository
from backend.middleware import (
    SecurityHeadersMiddleware,
    SlidingWindowRateLimiter,
    get_rate_limiter_backend,
)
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
from backend.routes.sync import router as sync_router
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


def _ensure_bootstrap_admin() -> None:
    """Idempotently seed bootstrap admin only if no admin user exists in DB or store."""
    boot_pw = os.getenv("AEGIS_BOOTSTRAP_ADMIN_PASSWORD", "").strip()
    if not boot_pw:
        return
    boot_user = os.getenv("AEGIS_BOOTSTRAP_ADMIN_USER", "admin").strip() or "admin"
    if boot_user in _USER_STORE:
        return
    try:
        repo = get_repository()
        if hasattr(repo, "get_user_credentials"):
            existing = repo.get_user_credentials(boot_user)
            if existing is not None:
                # Never overwrite an existing administrator password in PostgreSQL.
                return
            if hasattr(repo, "upsert_user_credentials"):
                pw_hash = hash_password(boot_pw)
                uid = repo.upsert_user_credentials(
                    username=boot_user,
                    full_name="Aegis Administrator",
                    role=Role.admin,
                    password_hash=pw_hash,
                )
                _USER_STORE[boot_user] = UserRecord(
                    user_id=uid,
                    username=boot_user,
                    role=Role.admin,
                    password_hash=pw_hash,
                )
                return
    except Exception:
        pass
    register_user(
        user_id="00000000-0000-0000-0000-000000000001",
        username=boot_user,
        password=boot_pw,
        role=Role.admin,
    )


def _ensure_dev_seed_users() -> None:
    """Seed dev-only users for all 5 roles when not running in production."""
    _ensure_bootstrap_admin()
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


_startup_settings = get_settings()
app = FastAPI(
    title="Aegis Crowd Safety API",
    version="0.3.0",
    docs_url="/docs" if _startup_settings.enable_api_docs else None,
    redoc_url="/redoc" if _startup_settings.enable_api_docs else None,
    openapi_url="/openapi.json" if _startup_settings.enable_api_docs else None,
)

app.add_middleware(SlidingWindowRateLimiter)
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=list(_startup_settings.cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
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
app.include_router(sync_router)
app.include_router(ws_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    """Liveness health check endpoint."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "aegis-backend",
        "deployment_mode": settings.deployment_mode,
        "environment": settings.environment,
    }


@app.get("/ready")
def readiness_check(response: Response) -> dict[str, str]:
    """Readiness endpoint reporting active deployment mode and subsystem backends."""
    settings = get_settings()
    try:
        db_backend = get_database_backend_name()
    except RuntimeError as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "not_ready",
            "deployment_mode": settings.deployment_mode,
            "environment": settings.environment,
            "database_backend": "unavailable",
            "detail": str(exc),
        }
    return {
        "status": "ready",
        "deployment_mode": settings.deployment_mode,
        "environment": settings.environment,
        "database_backend": db_backend,
        "rate_limiter_backend": get_rate_limiter_backend(),
    }


@app.post("/api/v1/auth/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    response: Response,
    set_cookie: bool = False,
) -> TokenResponse:
    """Authenticate user credentials and return a signed HS256 JWT (plus optional HttpOnly cookie)."""
    _ensure_dev_seed_users()
    user = _USER_STORE.get(payload.username)
    if user is None:
        try:
            repo = get_repository()
            if hasattr(repo, "get_user_credentials"):
                db_user = repo.get_user_credentials(payload.username)
                if db_user is not None:
                    user = UserRecord(
                        user_id=db_user[0],
                        username=db_user[1],
                        role=db_user[2],
                        password_hash=db_user[3],
                    )
        except Exception:
            pass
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
    if set_cookie:
        is_secure_cookie = (
            settings.environment.lower() == "production"
            or settings.deployment_mode == "cloud"
        )
        response.set_cookie(
            key=AUTH_COOKIE_NAME,
            value=token,
            max_age=settings.jwt_expires_seconds,
            httponly=True,
            secure=is_secure_cookie,
            samesite="none" if is_secure_cookie else "lax",
            path="/",
        )
    return TokenResponse(
        access_token=token,
        expires_in=settings.jwt_expires_seconds,
    )


@app.post("/api/v1/auth/logout")
def logout(response: Response) -> dict[str, str]:
    """Clear the HttpOnly session cookie."""
    response.delete_cookie(key=AUTH_COOKIE_NAME, path="/")
    return {"status": "logged_out"}


class CreateUserRequest(BaseModel):
    """Admin-only user provisioning payload."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1)
    password: str = Field(min_length=8)
    full_name: str = Field(min_length=1)
    role: Role


@app.post("/api/v1/auth/users", status_code=status.HTTP_201_CREATED)
def provision_user(
    payload: CreateUserRequest,
    current_user: UserClaims = Depends(require_roles(Role.admin)),
) -> dict[str, str]:
    """Create or update a user in persistent DB (when Postgres) and active user store."""
    _ = current_user
    pw_hash = hash_password(payload.password)
    uid = f"user-{payload.username}"
    repo = get_repository()
    if hasattr(repo, "upsert_user_credentials"):
        uid = repo.upsert_user_credentials(
            username=payload.username,
            full_name=payload.full_name,
            role=payload.role,
            password_hash=pw_hash,
        )
    _USER_STORE[payload.username] = UserRecord(
        user_id=uid,
        username=payload.username,
        role=payload.role,
        password_hash=pw_hash,
    )
    return {"user_id": uid, "username": payload.username, "role": payload.role.value}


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
