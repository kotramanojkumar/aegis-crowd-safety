"""Stage 3 security remediation regression tests (SEC-007, SEC-008, SEC-009, CORS, proxy)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.auth import AUTH_COOKIE_NAME
from backend.config import Settings
from backend.main import app
from backend.middleware import SlidingWindowRateLimiter
from backend.pairing import MAX_FRAME_BYTES, PairingTokenStore, get_pairing_store


def _login(client: TestClient, username: str = "admin", password: str = "dev-admin-pass") -> str:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_sec007_httponly_cookie_auth_and_no_pwa_localstorage() -> None:
    pwa_client_src = Path("responder-pwa/src/api/client.ts").read_text(encoding="utf-8")
    assert "localStorage" not in pwa_client_src
    assert "credentials: 'include'" in pwa_client_src

    client = TestClient(app)
    res = client.post(
        "/api/v1/auth/login?set_cookie=true",
        json={"username": "volunteer", "password": "dev-volunteer-pass"},
    )
    assert res.status_code == 200
    assert AUTH_COOKIE_NAME in res.cookies

    # Cookie-only authentication works without Authorization header
    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "volunteer"

    logout_res = client.post("/api/v1/auth/logout")
    assert logout_res.status_code == 200
    me_after = client.get("/api/v1/auth/me")
    assert me_after.status_code == 401


def test_sec008_pairing_prunes_expired_and_enforces_allowed_hosts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = PairingTokenStore(ttl_seconds=10, session_ttl_seconds=10)
    t0 = datetime(2026, 1, 1, 0, 0, 0, tzinfo=timezone.utc)
    _, raw_tok, _ = store.issue_token(camera_id="cam-1", now=t0)
    store.redeem(raw_tok, now=t0 + timedelta(seconds=1))
    assert len(store._tokens) == 1
    assert len(store._sessions) == 1

    # After expiry, issuing a new token prunes expired tokens and sessions
    store.issue_token(camera_id="cam-2", now=t0 + timedelta(seconds=30))
    assert len(store._tokens) == 1
    assert len(store._sessions) == 0

    monkeypatch.setenv("AEGIS_ALLOWED_PAIRING_HOSTS", "192.168.1.50")
    client = TestClient(app)
    token = _login(client, "admin", "dev-admin-pass")
    headers = {"Authorization": f"Bearer {token}"}

    bad_host = client.post(
        "/api/v1/cameras/pair-qr",
        json={"lan_ip": "evil.example.com"},
        headers=headers,
    )
    assert bad_host.status_code == 400

    malformed_host = client.post(
        "/api/v1/cameras/pair-qr",
        json={"lan_ip": "192.168.1.50/evil"},
        headers=headers,
    )
    assert malformed_host.status_code == 400

    ok_host = client.post(
        "/api/v1/cameras/pair-qr",
        json={"lan_ip": "192.168.1.50"},
        headers=headers,
    )
    assert ok_host.status_code == 200
    assert ok_host.json()["pairing_url"].startswith("https://192.168.1.50:")


def test_sec009_bounded_streaming_rejects_oversized_frame_early() -> None:
    store = get_pairing_store()
    store.clear()
    client = TestClient(app)
    admin_tok = _login(client, "admin", "dev-admin-pass")

    qr_res = client.post(
        "/api/v1/cameras/pair-qr",
        json={"camera_id": "cam-phone-sec009"},
        headers={"Authorization": f"Bearer {admin_tok}"},
    )
    assert qr_res.status_code == 200
    pair_token = qr_res.json()["token"]

    redeem_res = client.post(f"/api/v1/cameras/pair/{pair_token}/redeem")
    assert redeem_res.status_code == 200
    cam_token = redeem_res.json()["camera_token"]
    upload_endpoint = redeem_res.json()["upload_endpoint"]

    oversized = b"\xff\xd8\xff" + b"0" * (MAX_FRAME_BYTES + 1024)
    res = client.post(
        upload_endpoint,
        content=oversized,
        headers={
            "Authorization": f"Bearer {cam_token}",
            "Content-Type": "image/jpeg",
        },
    )
    assert res.status_code == 413


def test_settings_modes_cors_and_readiness(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AEGIS_ENV", "production")
    monkeypatch.setenv("AEGIS_DEPLOYMENT_MODE", "cloud")
    monkeypatch.setenv("AEGIS_JWT_SECRET", "super-strong-prod-secret-value-12345")
    monkeypatch.setenv("AEGIS_CORS_ORIGINS", "*")
    with pytest.raises(ValueError, match="Wildcard"):
        Settings.from_env()

    monkeypatch.setenv("AEGIS_CORS_ORIGINS", "https://aegis.example.com")
    settings = Settings.from_env()
    assert settings.deployment_mode == "cloud"
    assert settings.enable_api_docs is False
    assert settings.cors_origins == ("https://aegis.example.com",)

    client = TestClient(app)
    health = client.get("/health")
    assert health.status_code == 200
    assert health.json()["deployment_mode"] == "cloud"

    # In production without a persistent DB URL, /ready must fail safely with 503
    ready_no_db = client.get("/ready")
    assert ready_no_db.status_code == 503
    assert ready_no_db.json()["status"] == "not_ready"

    # With a persistent DB URL configured, /ready returns 200
    monkeypatch.setenv("AEGIS_DATABASE_URL", "sqlite:///:memory:")
    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["database_backend"] == "sqlite"
    assert ready.json()["rate_limiter_backend"] == "in_memory"


def test_trusted_proxy_rate_limiter_ignores_spoofed_xff(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    SlidingWindowRateLimiter.reset()
    monkeypatch.setenv("AEGIS_RATE_LIMIT_LOGIN_MAX_REQUESTS", "2")
    monkeypatch.setenv("AEGIS_RATE_LIMIT_LOGIN_WINDOW_SECONDS", "60")
    monkeypatch.delenv("AEGIS_TRUSTED_PROXIES", raising=False)

    client = TestClient(app)
    for idx in range(2):
        r = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "wrong"},
            headers={"X-Forwarded-For": f"10.0.0.{idx + 1}"},
        )
        assert r.status_code == 401

    # Third attempt with different spoofed XFF still hits 429 because proxy isn't trusted
    blocked = client.post(
        "/api/v1/auth/login",
        json={"username": "admin", "password": "wrong"},
        headers={"X-Forwarded-For": "10.0.0.99"},
    )
    assert blocked.status_code == 429
    SlidingWindowRateLimiter.reset()
