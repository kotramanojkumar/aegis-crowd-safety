"""Unit tests for backend config, contracts, auth, and FastAPI endpoints."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from backend.auth import (
    TokenError,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from backend.config import DEV_ONLY_JWT_SECRET_FALLBACK, Settings, get_settings
from backend.contracts import (
    IncidentStatus,
    ResponderLocationUpdate,
    Role,
    SourceType,
    TelemetryCountEvent,
    ZoneType,
)
from backend.main import app, register_user


async def _asgi_request(
    method: str,
    path: str,
    *,
    headers: dict[str, str] | None = None,
    json_body: dict | None = None,
) -> tuple[int, dict]:
    """Invoke the FastAPI ASGI app directly without requiring httpx."""
    raw_body = (
        json.dumps(json_body).encode("utf-8") if json_body is not None else b""
    )
    raw_headers: list[tuple[bytes, bytes]] = []
    if json_body is not None:
        raw_headers.append((b"content-type", b"application/json"))
    for key, value in (headers or {}).items():
        raw_headers.append((key.lower().encode("latin-1"), value.encode("latin-1")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": b"",
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    sent_once = False
    response_status = 500
    response_chunks: list[bytes] = []

    async def receive() -> dict:
        nonlocal sent_once
        if not sent_once:
            sent_once = True
            return {"type": "http.request", "body": raw_body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message: dict) -> None:
        nonlocal response_status
        if message["type"] == "http.response.start":
            response_status = message["status"]
        elif message["type"] == "http.response.body":
            response_chunks.append(message.get("body", b""))

    await app(scope, receive, send)
    body_bytes = b"".join(response_chunks)
    parsed = json.loads(body_bytes.decode("utf-8")) if body_bytes else {}
    return response_status, parsed


def test_settings_defaults_and_production_guard(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AEGIS_ENV", raising=False)
    monkeypatch.delenv("AEGIS_JWT_SECRET", raising=False)
    settings = get_settings()
    assert settings.gps_stale_threshold_seconds == 120
    assert settings.jwt_secret == DEV_ONLY_JWT_SECRET_FALLBACK

    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret=DEV_ONLY_JWT_SECRET_FALLBACK)

    prod_settings = Settings(environment="production", jwt_secret="strong-prod-secret")
    assert prod_settings.environment == "production"


def test_domain_enums() -> None:
    assert {r.value for r in Role} == {
        "admin",
        "supervisor",
        "security",
        "medical",
        "volunteer",
    }
    assert {s.value for s in SourceType} == {"USB", "PHONE", "RTSP", "SIMULATED"}
    assert {i.value for i in IncidentStatus} == {
        "Created",
        "Notified",
        "Acknowledged",
        "Assigned",
        "Resolved",
    }
    assert {z.value for z in ZoneType} == {
        "general",
        "entry",
        "exit",
        "restricted",
        "danger",
        "water_edge",
        "medical",
    }


def test_telemetry_count_event_validation_and_no_video_fields() -> None:
    ts = datetime(2026, 11, 30, 9, 0, 0, tzinfo=timezone.utc)
    event = TelemetryCountEvent(
        zone_id="zone-a",
        camera_id="cam-01",
        ts=ts,
        person_count=42,
        uncertainty_low=38.0,
        uncertainty_high=46.0,
        density_p_m2=1.4,
        correction_source="manual_calibration",
        is_simulated=False,
    )
    assert event.person_count == 42
    assert event.ts.tzinfo == timezone.utc
    assert "frame" not in TelemetryCountEvent.model_fields
    assert "video" not in TelemetryCountEvent.model_fields
    assert "image" not in TelemetryCountEvent.model_fields

    # Reject extra frame/video/image fields
    with pytest.raises(ValidationError):
        TelemetryCountEvent(
            zone_id="zone-a",
            camera_id="cam-01",
            ts=ts,
            person_count=10,
            uncertainty_low=8.0,
            uncertainty_high=12.0,
            density_p_m2=0.5,
            is_simulated=True,
            frame_b64="not-allowed",  # type: ignore[call-arg]
        )

    # Reject negative count
    with pytest.raises(ValidationError):
        TelemetryCountEvent(
            zone_id="zone-a",
            camera_id="cam-01",
            ts=ts,
            person_count=-1,
            uncertainty_low=0.0,
            uncertainty_high=1.0,
            density_p_m2=0.0,
            is_simulated=True,
        )

    # Reject inverted uncertainty bounds
    with pytest.raises(ValidationError):
        TelemetryCountEvent(
            zone_id="zone-a",
            camera_id="cam-01",
            ts=ts,
            person_count=5,
            uncertainty_low=10.0,
            uncertainty_high=5.0,
            density_p_m2=0.2,
            is_simulated=True,
        )

    # Reject naive datetime
    with pytest.raises(ValidationError):
        TelemetryCountEvent(
            zone_id="zone-a",
            camera_id="cam-01",
            ts=datetime(2026, 11, 30, 9, 0, 0),
            person_count=5,
            uncertainty_low=4.0,
            uncertainty_high=6.0,
            density_p_m2=0.2,
            is_simulated=True,
        )


def test_responder_location_update_consent_and_staleness() -> None:
    updated_at = datetime(2026, 11, 30, 9, 0, 0, tzinfo=timezone.utc)

    # Consent False clears coordinates
    no_consent = ResponderLocationUpdate(
        responder_id="resp-1",
        lat=12.9716,
        lon=77.5946,
        gps_consent=False,
        location_updated_at=updated_at,
    )
    assert no_consent.lat is None
    assert no_consent.lon is None

    # Consent True requires coordinates
    with pytest.raises(ValidationError):
        ResponderLocationUpdate(
            responder_id="resp-1",
            lat=None,
            lon=None,
            gps_consent=True,
            location_updated_at=updated_at,
        )

    with_consent = ResponderLocationUpdate(
        responder_id="resp-1",
        lat=12.9716,
        lon=77.5946,
        gps_consent=True,
        location_updated_at=updated_at,
    )
    assert with_consent.lat == 12.9716
    assert with_consent.lon == 77.5946
    assert not with_consent.is_stale(
        now=updated_at + timedelta(seconds=120),
        threshold_sec=120,
    )
    assert with_consent.is_stale(
        now=updated_at + timedelta(seconds=121),
        threshold_sec=120,
    )


def test_password_hashing_and_verification() -> None:
    hashed_1 = hash_password("correct-horse-battery-staple", iterations=10_000)
    hashed_2 = hash_password("correct-horse-battery-staple", iterations=10_000)
    assert hashed_1 != hashed_2
    assert verify_password("correct-horse-battery-staple", hashed_1)
    assert not verify_password("wrong-password", hashed_1)
    assert not verify_password("anything", "malformed-hash")


def test_jwt_encode_decode_and_expiration() -> None:
    now = datetime(2026, 11, 30, 9, 0, 0, tzinfo=timezone.utc)
    token = create_access_token(
        sub="user-1",
        username="supervisor1",
        role=Role.supervisor,
        secret="unit-test-secret",
        expires_seconds=300,
        now=now,
    )
    claims = decode_access_token(
        token,
        secret="unit-test-secret",
        now=now + timedelta(seconds=299),
    )
    assert claims.sub == "user-1"
    assert claims.username == "supervisor1"
    assert claims.role == Role.supervisor

    # Expired token
    with pytest.raises(TokenError):
        decode_access_token(
            token,
            secret="unit-test-secret",
            now=now + timedelta(seconds=300),
        )

    # Wrong secret
    with pytest.raises(TokenError):
        decode_access_token(
            token,
            secret="wrong-secret",
            now=now + timedelta(seconds=10),
        )


def test_fastapi_endpoints_auth_and_rbac(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AEGIS_JWT_SECRET", "test-endpoint-secret")
    register_user(
        user_id="u-sec-1",
        username="sec_officer",
        password="sec-password",
        role=Role.security,
    )
    register_user(
        user_id="u-adm-1",
        username="admin_user",
        password="admin-password",
        role=Role.admin,
    )

    # 1. /health
    status_code, body = asyncio.run(_asgi_request("GET", "/health"))
    assert status_code == 200
    assert body["status"] == "ok"

    # 2. /api/v1/auth/me without token -> 401
    status_code, _ = asyncio.run(_asgi_request("GET", "/api/v1/auth/me"))
    assert status_code == 401

    # 3. Invalid login -> 401
    status_code, _ = asyncio.run(
        _asgi_request(
            "POST",
            "/api/v1/auth/login",
            json_body={"username": "sec_officer", "password": "wrong"},
        )
    )
    assert status_code == 401

    # 4. Security user login + /me + /admin/ping (403)
    status_code, login_body = asyncio.run(
        _asgi_request(
            "POST",
            "/api/v1/auth/login",
            json_body={"username": "sec_officer", "password": "sec-password"},
        )
    )
    assert status_code == 200
    sec_token = login_body["access_token"]

    status_code, me_body = asyncio.run(
        _asgi_request(
            "GET",
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {sec_token}"},
        )
    )
    assert status_code == 200
    assert me_body["username"] == "sec_officer"
    assert me_body["role"] == "security"

    status_code, _ = asyncio.run(
        _asgi_request(
            "GET",
            "/api/v1/admin/ping",
            headers={"Authorization": f"Bearer {sec_token}"},
        )
    )
    assert status_code == 403

    # 5. Admin user login + /admin/ping (200)
    status_code, admin_login = asyncio.run(
        _asgi_request(
            "POST",
            "/api/v1/auth/login",
            json_body={"username": "admin_user", "password": "admin-password"},
        )
    )
    assert status_code == 200
    admin_token = admin_login["access_token"]

    status_code, ping_body = asyncio.run(
        _asgi_request(
            "GET",
            "/api/v1/admin/ping",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
    )
    assert status_code == 200
    assert ping_body == {"status": "ok", "admin": "admin_user"}
