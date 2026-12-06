"""Security utilities: Argon2 hashing, JWT tokens, TOTP 2FA, Fernet encryption, rate limiting."""
from __future__ import annotations

import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime, timedelta, timezone

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException, status

from .config import get_settings

_ph = PasswordHasher()
_rate_lock = threading.Lock()
_login_attempts: dict[str, list[float]] = defaultdict(list)
_revoked_jtis: dict[str, float] = {}  # jti -> exp_epoch


def revoke_token_jti(jti: str, exp_epoch: float | None = None) -> None:
    if not jti:
        return
    now = time.time()
    exp = exp_epoch if exp_epoch is not None else now + 86400
    with _rate_lock:
        # Prune expired entries to keep memory bounded
        expired = [k for k, v in _revoked_jtis.items() if v < now]
        for k in expired:
            _revoked_jtis.pop(k, None)
        _revoked_jtis[jti] = exp


def is_token_revoked(jti: str | None) -> bool:
    if not jti:
        return False
    now = time.time()
    with _rate_lock:
        exp = _revoked_jtis.get(jti)
        if exp is None:
            return False
        if exp < now:
            _revoked_jtis.pop(jti, None)
            return False
        return True


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def create_token(subject: str, token_type: str, ttl_sec: int) -> str:
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload = {
        "sub": subject,
        "type": token_type,
        "jti": uuid.uuid4().hex,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=ttl_sec)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str, expected_type: str) -> dict:
    settings = get_settings()
    try:
        payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token expired") from exc
    except jwt.InvalidTokenError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc
    if payload.get("type") != expected_type:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token type")
    if is_token_revoked(payload.get("jti")):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token has been revoked")
    return payload


def check_login_rate_limit(client_ip: str) -> None:
    settings = get_settings()
    now = time.monotonic()
    cutoff = now - settings.login_rate_limit_window_sec
    with _rate_lock:
        recent = [t for t in _login_attempts[client_ip] if t > cutoff]
        _login_attempts[client_ip] = recent
        if len(recent) >= settings.login_rate_limit_attempts:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many login attempts. Please wait and try again.",
            )
        recent.append(now)


def reset_login_rate_limit(client_ip: str) -> None:
    with _rate_lock:
        _login_attempts.pop(client_ip, None)


def generate_totp_secret() -> str:
    return pyotp.random_base32()


def verify_totp(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    key = get_settings().encryption_key
    if not key:
        raise HTTPException(status_code=500, detail="CS_ENCRYPTION_KEY must be configured to store secrets.")
    return Fernet(key.encode()).encrypt(plaintext.encode()).decode()


def decrypt_secret(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    key = get_settings().encryption_key
    if not key:
        raise HTTPException(status_code=500, detail="CS_ENCRYPTION_KEY is not configured.")
    try:
        return Fernet(key.encode()).decrypt(ciphertext.encode()).decode()
    except InvalidToken as exc:
        raise HTTPException(status_code=500, detail="Failed to decrypt stored secret.") from exc


def decode_stored_uri(stored: str) -> str:
    if not stored:
        return ""
    if stored.startswith("enc:"):
        return decrypt_secret(stored[4:])
    if stored.startswith("plain:"):
        return stored[6:]
    return decrypt_secret(stored)
