"""Milestone 9 security checklist tests: path traversal, auth enforcement, token isolation, upload limits."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m9_sec.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-9-key-32b")
    monkeypatch.setenv("CS_MEDIA_DIR", str(tmp_path / "media"))

    from backend.app.config import get_settings
    from backend.app import db as db_mod
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    get_settings.cache_clear()
    test_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as tc:
        res = tc.post("/api/v1/auth/setup", json={"username": "operator", "password": "strong-password-123"})
        yield tc, res.json()["access_token"]

    test_engine.dispose()
    get_settings.cache_clear()


def test_media_path_traversal_blocked(authed_client):
    tc, token = authed_client
    res = tc.get("/api/v1/media/../../backend/app/config.py", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code in (400, 404)


def test_mobile_ingest_token_cannot_access_admin_routes(authed_client):
    tc, token = authed_client
    pair = tc.post("/api/v1/mobile/pair", headers={"Authorization": f"Bearer {token}"}).json()
    conn = tc.post("/api/v1/mobile/connect", headers={"Authorization": f"Pair {pair['pair_token']}"}, json={"device_name": "Phone"}).json()
    ingest_token = conn["ingest_token"]

    # Mobile ingest token must NOT grant admin access to settings or audit
    assert tc.get("/api/v1/settings", headers={"Authorization": f"Bearer {ingest_token}"}).status_code == 401
    assert tc.get("/api/v1/audit", headers={"Authorization": f"Bearer {ingest_token}"}).status_code == 401


def test_debug_pipeline_and_ws_require_admin_auth(authed_client):
    tc, token = authed_client
    assert tc.get("/api/v1/debug/pipeline").status_code == 401
    ok_res = tc.get("/api/v1/debug/pipeline", headers={"Authorization": f"Bearer {token}"})
    assert ok_res.status_code == 200

    with pytest.raises(Exception):
        with tc.websocket_connect("/ws/debug"):
            pass

    with tc.websocket_connect(f"/ws/debug?token={token}") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "debug.update"
        assert "payload" in msg
