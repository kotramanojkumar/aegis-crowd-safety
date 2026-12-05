"""Milestone 3 tests: Zones, Tripwires, Density, Directional Counting, and Live Telemetry."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vision.analytics import CrowdAnalyticsEngine, TripwireConfig, ZoneConfig


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m3.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-3-key-32b")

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


def test_analytics_engine_occupancy_density_and_tripwire():
    engine = CrowdAnalyticsEngine()
    zone = ZoneConfig(
        id="z1",
        name="Plaza",
        zone_type="normal",
        polygon_norm=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
        area_sqm=10.0,
        max_occupancy=5,
        density_limit=0.4,
        dwell_limit_sec=30,
        is_calibrated=True,
    )
    tw = TripwireConfig(id="tw1", name="Gate", line_norm=[[0.0, 0.5], [1.0, 0.5]], direction_vec=[0.0, -1.0])

    # Frame 1: Track 1 below line (0.5, 0.7), Track 2 inside zone above line (0.4, 0.3)
    zm, tm = engine.evaluate([(1, 0.5, 0.7), (2, 0.4, 0.3)], [zone], [tw], now=1.0)
    assert zm[0].occupancy == 2
    assert zm[0].density_sqm == 0.2
    assert tm[0].entries == 0 and tm[0].exits == 0

    # Frame 2: Track 1 crosses upward (0.5, 0.3) -> dot([0, -0.4], [0, -1]) > 0 => entry
    zm, tm = engine.evaluate([(1, 0.5, 0.3), (2, 0.4, 0.3)], [zone], [tw], now=2.0)
    assert tm[0].entries == 1
    assert tm[0].exits == 0

    # Frame 3: Track 2 crosses downward (0.4, 0.7) -> exit
    zm, tm = engine.evaluate([(1, 0.5, 0.3), (2, 0.4, 0.7)], [zone], [tw], now=3.0)
    assert tm[0].entries == 1
    assert tm[0].exits == 1


def test_zone_tripwire_crud_and_ws_live(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    cam = tc.post("/api/v1/cameras", headers=headers, json={"name": "Cam 1", "source_type": "file", "source_uri": "samples/demo_crowd.mp4"}).json()

    z_res = tc.post(
        "/api/v1/zones",
        headers=headers,
        json={
            "camera_id": cam["id"],
            "name": "Concourse",
            "zone_type": "normal",
            "polygon_norm": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
            "area_sqm": 20.0,
            "max_occupancy": 25,
            "density_limit": 2.5,
        },
    )
    assert z_res.status_code == 201

    tw_res = tc.post(
        "/api/v1/tripwires",
        headers=headers,
        json={"camera_id": cam["id"], "name": "Entry", "line_norm": [[0.1, 0.5], [0.9, 0.5]], "direction_vec": [0, -1]},
    )
    assert tw_res.status_code == 201

    live_res = tc.get("/api/v1/analytics/live", headers=headers)
    assert live_res.status_code == 200
    assert "venue" in live_res.json()

    with tc.websocket_connect(f"/ws/live?token={token}") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "telemetry.update"
        assert "venue" in msg["payload"]

    # New zone types accepted
    for zt in ("high_density", "emergency", "medical", "queue"):
        zr = tc.post(
            "/api/v1/zones",
            headers=headers,
            json={
                "camera_id": cam["id"],
                "name": f"Zone {zt}",
                "zone_type": zt,
                "polygon_norm": [[0.1, 0.1], [0.4, 0.1], [0.4, 0.4], [0.1, 0.4]],
            },
        )
        assert zr.status_code == 201

    # Degenerate collinear polygon rejected
    bad_poly = tc.post(
        "/api/v1/zones",
        headers=headers,
        json={
            "camera_id": cam["id"],
            "name": "Degenerate Zone",
            "zone_type": "normal",
            "polygon_norm": [[0.1, 0.1], [0.2, 0.2], [0.3, 0.3]],
        },
    )
    assert bad_poly.status_code == 422
