"""Milestone 7 tests: Responder contacts, incident dispatch, and no-login token-gated response updates."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m7.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-7-key-32b")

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


def test_responder_dispatch_and_no_login_response(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    resp = tc.post(
        "/api/v1/responders",
        headers=headers,
        json={"name": "Asha Verma", "team": "medical", "phone": "+919999999999", "email": "asha@example.com"},
    )
    assert resp.status_code == 201
    resp_id = resp.json()["id"]

    inc = tc.post("/api/v1/incidents", headers=headers, json={"title": "Medical Assist", "severity": "critical"}).json()

    disp = tc.post(f"/api/v1/incidents/{inc['id']}/dispatch", headers=headers, json={"responder_id": resp_id})
    assert disp.status_code == 201
    link_token = disp.json()["dispatches"][0]["token"]

    # Public no-login responder view
    pub_get = tc.get(f"/api/v1/respond/{link_token}")
    assert pub_get.status_code == 200
    assert pub_get.json()["incident"]["code"] == inc["code"]

    # Responder accepts with ETA and then marks reached -> incident moves to in_progress
    acc = tc.post(f"/api/v1/respond/{link_token}", json={"action": "accept", "eta_minutes": 3, "note": "On my way"})
    assert acc.status_code == 200
    assert acc.json()["dispatch_status"] == "accepted"

    reached = tc.post(f"/api/v1/respond/{link_token}", json={"action": "reached", "lat": 28.61, "lng": 77.21})
    assert reached.status_code == 200
    assert reached.json()["dispatch_status"] == "reached"
    assert reached.json()["incident_status"] == "in_progress"

    # Invalid token rejected
    assert tc.get("/api/v1/respond/nonexistent-token").status_code == 404
