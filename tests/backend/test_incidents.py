"""Milestone 5 tests: Incident creation, strict lifecycle transitions, notes+attachments, and PDF report."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m5.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-5-key-32b")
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


def test_incident_lifecycle_notes_and_pdf(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    # Manual creation
    create_res = tc.post(
        "/api/v1/incidents",
        headers=headers,
        json={"title": "Gate B Bottleneck", "severity": "critical", "summary": "Queue backed up"},
    )
    assert create_res.status_code == 201
    inc = create_res.json()
    inc_id = inc["id"]
    assert inc["status"] == "created"

    # Invalid transition: created -> resolved must fail (422)
    bad_tr = tc.post(f"/api/v1/incidents/{inc_id}/transition", headers=headers, json={"to_status": "resolved"})
    assert bad_tr.status_code == 422

    # Valid transitions: created -> acknowledged -> in_progress -> resolved
    assert tc.post(f"/api/v1/incidents/{inc_id}/transition", headers=headers, json={"to_status": "acknowledged"}).status_code == 200
    assert tc.post(f"/api/v1/incidents/{inc_id}/transition", headers=headers, json={"to_status": "in_progress"}).status_code == 200
    assert tc.post(f"/api/v1/incidents/{inc_id}/transition", headers=headers, json={"to_status": "resolved"}).status_code == 200

    # Add note with attachment
    note_res = tc.post(
        f"/api/v1/incidents/{inc_id}/notes",
        headers=headers,
        data={"note": "Opened secondary exit"},
        files={"file": ("evidence.txt", b"gate opened", "text/plain")},
    )
    assert note_res.status_code == 201
    assert note_res.json()["attachment_key"].startswith("attachments/")

    # PDF report
    pdf_res = tc.get(f"/api/v1/incidents/{inc_id}/report.pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-1.4")
