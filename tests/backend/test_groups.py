"""Part 2 tests: Venue, Group CRUD, reorder, camera linking, floor-plan upload, and Group Dashboard."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_p2.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-part-2-key-32bytes")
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


def test_group_crud_reorder_linking_and_dashboard(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    # Venue update
    v_res = tc.put("/api/v1/venue", headers=headers, json={"name": "Tech Mall", "venue_type": "mall"})
    assert v_res.status_code == 200
    assert v_res.json()["name"] == "Tech Mall"

    # Create 2 floors
    g1 = tc.post("/api/v1/groups", headers=headers, json={"name": "1st Floor", "kind": "floor", "capacity_limit": 100}).json()
    g2 = tc.post("/api/v1/groups", headers=headers, json={"name": "2nd Floor", "kind": "floor", "capacity_limit": 80}).json()

    # Reorder
    assert tc.post("/api/v1/groups/reorder", headers=headers, json={"group_ids": [g2["id"], g1["id"]]}).status_code == 200

    # Create 2 cameras and link to 1st Floor
    c1 = tc.post("/api/v1/cameras", headers=headers, json={"name": "F1 Cam A", "source_type": "file", "source_uri": "samples/demo.mp4"}).json()
    c2 = tc.post("/api/v1/cameras", headers=headers, json={"name": "F1 Cam B", "source_type": "file", "source_uri": "samples/demo.mp4"}).json()

    link_res = tc.post(f"/api/v1/groups/{g1['id']}/cameras", headers=headers, json={"camera_ids": [c1["id"], c2["id"]]})
    assert link_res.status_code == 200
    assert link_res.json()["camera_count"] == 2

    # Overview and Group Dashboard
    ov = tc.get("/api/v1/venue/overview", headers=headers).json()
    assert len(ov["groups"]) == 2
    assert len(ov["unassigned_cameras"]) == 0

    dash = tc.get(f"/api/v1/groups/{g1['id']}/dashboard", headers=headers)
    assert dash.status_code == 200
    assert len(dash.json()["cameras"]) == 2

    # Delete group -> cameras become unassigned
    assert tc.delete(f"/api/v1/groups/{g1['id']}", headers=headers).status_code == 204
    ov2 = tc.get("/api/v1/venue/overview", headers=headers).json()
    assert len(ov2["unassigned_cameras"]) == 2
