"""Zero-external-dependency PBKDF2 password hashing, HS256 JWT, and FastAPI RBAC."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.config import get_settings
from backend.contracts import Role, UserClaims

PBKDF2_ALGORITHM = "pbkdf2_sha256"
DEFAULT_PBKDF2_ITERATIONS = 200_000
AUTH_COOKIE_NAME = "aegis_session"

security_scheme = HTTPBearer(auto_error=False)


class TokenError(ValueError):
    """Raised when a JWT cannot be decoded, verified, or is expired."""


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def hash_password(
    password: str,
    *,
    iterations: int = DEFAULT_PBKDF2_ITERATIONS,
    salt: bytes | None = None,
) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    if not password:
        raise ValueError("Password must not be empty.")
    salt_bytes = salt if salt is not None else os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        iterations,
    )
    return (
        f"{PBKDF2_ALGORITHM}${iterations}$"
        f"{_b64url_encode(salt_bytes)}${_b64url_encode(digest)}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    if not password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4:
        return False
    algorithm, iter_str, salt_b64, expected_b64 = parts
    if algorithm != PBKDF2_ALGORITHM:
        return False
    try:
        iterations = int(iter_str)
        if iterations <= 0:
            return False
        salt_bytes = _b64url_decode(salt_b64)
        expected_digest = _b64url_decode(expected_b64)
    except (ValueError, TypeError):
        return False

    actual_digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt_bytes,
        iterations,
    )
    return hmac.compare_digest(actual_digest, expected_digest)


def create_access_token(
    *,
    sub: str,
    username: str,
    role: Role | str,
    secret: str | None = None,
    expires_seconds: int | None = None,
    now: datetime | None = None,
) -> str:
    """Encode and sign an HS256 JWT using Python stdlib hmac/base64/json."""
    settings = get_settings()
    signing_secret = secret if secret is not None else settings.jwt_secret
    ttl = expires_seconds if expires_seconds is not None else settings.jwt_expires_seconds
    ref_now = now if now is not None else datetime.now(timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=timezone.utc)

    iat = int(ref_now.timestamp())
    exp = iat + int(ttl)
    role_value = role.value if isinstance(role, Role) else Role(role).value

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": sub,
        "username": username,
        "role": role_value,
        "iat": iat,
        "exp": exp,
    }

    header_segment = _b64url_encode(
        json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    payload_segment = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    signature = hmac.new(
        signing_secret.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()
    return f"{header_segment}.{payload_segment}.{_b64url_encode(signature)}"


def decode_access_token(
    token: str,
    *,
    secret: str | None = None,
    now: datetime | None = None,
) -> UserClaims:
    """Verify an HS256 JWT signature and expiration, returning UserClaims."""
    if not token or token.count(".") != 2:
        raise TokenError("Malformed JWT.")

    header_segment, payload_segment, signature_segment = token.split(".")
    try:
        header = json.loads(_b64url_decode(header_segment).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_segment).decode("utf-8"))
        provided_sig = _b64url_decode(signature_segment)
    except Exception as exc:
        raise TokenError("Invalid JWT encoding.") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise TokenError("Unsupported JWT algorithm.")
    if not isinstance(payload, dict):
        raise TokenError("Invalid JWT payload.")

    settings = get_settings()
    signing_secret = secret if secret is not None else settings.jwt_secret
    signing_input = f"{header_segment}.{payload_segment}".encode("ascii")
    expected_sig = hmac.new(
        signing_secret.encode("utf-8"),
        signing_input,
        hashlib.sha256,
    ).digest()

    if not hmac.compare_digest(provided_sig, expected_sig):
        raise TokenError("Invalid JWT signature.")

    ref_now = now if now is not None else datetime.now(timezone.utc)
    if ref_now.tzinfo is None:
        ref_now = ref_now.replace(tzinfo=timezone.utc)

    try:
        claims = UserClaims.model_validate(payload)
    except Exception as exc:
        raise TokenError("Invalid JWT claims.") from exc

    if int(ref_now.timestamp()) >= claims.exp:
        raise TokenError("JWT has expired.")

    return claims


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
) -> UserClaims:
    """FastAPI dependency extracting and validating Bearer JWT or HttpOnly session cookie."""
    token: str | None = None
    if credentials is not None and credentials.scheme.lower() == "bearer":
        token = credentials.credentials
    else:
        cookie_token = request.cookies.get(AUTH_COOKIE_NAME)
        if cookie_token:
            token = cookie_token

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        return decode_access_token(token)
    except TokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def require_roles(*roles: Role) -> Callable[..., UserClaims]:
    """FastAPI dependency factory enforcing that the authenticated user holds an allowed role."""
    allowed = frozenset(roles)

    def _role_guard(
        current_user: UserClaims = Depends(get_current_user),
    ) -> UserClaims:
        if current_user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions.",
            )
        return current_user

    return _role_guard
