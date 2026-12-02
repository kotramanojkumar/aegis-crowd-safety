"""Milestone 8 tests: Analytics overview, heatmap, prediction, evacuation ranking, and CSV/PDF exports."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m8.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-8-key-32b")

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


def test_analytics_prediction_evacuation_and_exports(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    cam = tc.post("/api/v1/cameras", headers=headers, json={"name": "Gate 1", "source_type": "file", "source_uri": "samples/demo_crowd.mp4"}).json()
    tc.post(
        "/api/v1/zones",
        headers=headers,
        json={"camera_id": cam["id"], "name": "Exit East", "zone_type": "entry_exit", "polygon_norm": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]},
    )
    tc.post("/api/v1/incidents", headers=headers, json={"title": "Test Incident", "severity": "warning"})

    assert tc.get("/api/v1/analytics/overview", headers=headers).status_code == 200
    assert tc.get("/api/v1/analytics/heatmap", headers=headers).status_code == 200
    pred = tc.get("/api/v1/analytics/prediction?horizon_min=20", headers=headers)
    assert pred.status_code == 200
    assert "predicted_occupancy" in pred.json()

    evac = tc.get("/api/v1/analytics/evacuation", headers=headers)
    assert evac.status_code == 200
    assert evac.json()["exits"][0]["recommended"] is True

    csv_res = tc.get("/api/v1/exports/csv", headers=headers)
    assert csv_res.status_code == 200
    assert "Test Incident" in csv_res.text

    pdf_res = tc.get("/api/v1/exports/pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF-1.4")
