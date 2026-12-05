"""Milestone 1 backend tests: health, first-run setup, Argon2+JWT auth, refresh, rate limit, audit log."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_cs.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-key-for-milestone-1-only")
    monkeypatch.setenv("CS_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")

    from backend.app.config import get_settings
    from backend.app import db as db_mod
    from backend.app import security as sec_mod

    get_settings.cache_clear()
    sec_mod._login_attempts.clear()

    # Rebind engine for isolated test DB
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as tc:
        yield tc

    test_engine.dispose()
    get_settings.cache_clear()


def test_healthz_is_public_and_up(client: TestClient):
    res = client.get("/healthz")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["db"] == "up"


def test_protected_routes_require_auth(client: TestClient):
    assert client.get("/api/v1/health").status_code == 401
    assert client.get("/api/v1/audit").status_code == 401


def test_first_run_setup_login_refresh_and_audit(client: TestClient):
    status_res = client.get("/api/v1/auth/status")
    assert status_res.status_code == 200
    assert status_res.json()["initialized"] is False

    setup_res = client.post(
        "/api/v1/auth/setup",
        json={"username": "operator", "password": "strong-password-123", "venue_name": "Test Station"},
    )
    assert setup_res.status_code == 201
    token = setup_res.json()["access_token"]
    assert token

    # Second setup must be rejected
    dup_res = client.post(
        "/api/v1/auth/setup",
        json={"username": "other", "password": "strong-password-123", "venue_name": "Other"},
    )
    assert dup_res.status_code == 409

    # Login succeeds
    login_res = client.post(
        "/api/v1/auth/login",
        json={"username": "operator", "password": "strong-password-123"},
    )
    assert login_res.status_code == 200
    assert "access_token" in login_res.json()

    # Refresh uses HttpOnly cookie set by login
    refresh_res = client.post("/api/v1/auth/refresh")
    assert refresh_res.status_code == 200
    refreshed_token = refresh_res.json()["access_token"]

    # Health & Audit log work with token
    headers = {"Authorization": f"Bearer {refreshed_token}"}
    health_res = client.get("/api/v1/health", headers=headers)
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"
    assert health_res.json()["system_state"] in {
        "LOW CROWD RISK",
        "HIGH CROWD RISK",
        "INSUFFICIENT DATA",
        "DEGRADED DETECTION",
        "CAMERA OFFLINE",
        "RISK ENGINE UNAVAILABLE",
    }
    assert isinstance(health_res.json()["workers"], list)

    audit_res = client.get("/api/v1/audit", headers=headers)
    assert audit_res.status_code == 200
    actions = [item["action"] for item in audit_res.json()["items"]]
    assert "auth.setup" in actions
    assert "auth.login" in actions


def test_login_rate_limit(client: TestClient):
    client.post(
        "/api/v1/auth/setup",
        json={"username": "operator", "password": "strong-password-123"},
    )
    for _ in range(5):
        res = client.post("/api/v1/auth/login", json={"username": "operator", "password": "wrong-password"})
        assert res.status_code == 401
    limited = client.post("/api/v1/auth/login", json={"username": "operator", "password": "wrong-password"})
    assert limited.status_code == 429


def test_public_register_requires_name_email_and_terms(client: TestClient):
    # Reject when terms are not accepted
    no_terms = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alex Rivera",
            "email": "alex@example.com",
            "username": "alex_r",
            "password": "password123",
            "accept_terms": False,
        },
    )
    assert no_terms.status_code == 422

    # Reject invalid email
    bad_email = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alex Rivera",
            "email": "not-an-email",
            "username": "alex_r",
            "password": "password123",
            "accept_terms": True,
        },
    )
    assert bad_email.status_code == 422

    # Valid registration
    ok = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alex Rivera",
            "email": "Alex@Example.com",
            "username": "alex_r",
            "password": "password123",
            "accept_terms": True,
        },
    )
    assert ok.status_code == 201
    body = ok.json()
    assert body["username"] == "alex_r"
    assert body["full_name"] == "Alex Rivera"
    assert body["email"] == "alex@example.com"
    assert body["access_token"]

    # Duplicate email rejected
    dup_email = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Alex Two",
            "email": "alex@example.com",
            "username": "alex_two",
            "password": "password123",
            "accept_terms": True,
        },
    )
    assert dup_email.status_code == 409

    # Login with registered account works
    login_res = client.post(
        "/api/v1/auth/login",
        json={"username": "alex_r", "password": "password123"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["access_token"]
    assert login_res.json()["role"] == "operator"

    # Profile & RBAC endpoints
    op_headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}
    me_res = client.get("/api/v1/auth/me", headers=op_headers)
    assert me_res.status_code == 200
    assert me_res.json()["username"] == "alex_r"
    assert me_res.json()["role"] == "operator"

    patch_me = client.patch("/api/v1/auth/me", headers=op_headers, json={"full_name": "Alex R. Updated"})
    assert patch_me.status_code == 200
    assert patch_me.json()["full_name"] == "Alex R. Updated"

    users_res = client.get("/api/v1/auth/users", headers=op_headers)
    assert users_res.status_code == 200
    assert len(users_res.json()["items"]) == 1

    # Operator cannot promote themselves
    uid = me_res.json()["id"]
    forbidden = client.patch(f"/api/v1/auth/users/{uid}", headers=op_headers, json={"role": "super_admin"})
    assert forbidden.status_code == 403

    # Environment endpoint
    env_res = client.get("/api/v1/environment", headers=op_headers)
    assert env_res.status_code == 200
    assert "heat_risk" in env_res.json()
    assert "stale" in env_res.json()
    assert "fetched_at" in env_res.json()
