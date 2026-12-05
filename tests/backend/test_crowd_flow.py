"""Synthetic & integration tests for Phase 2.2: Per-Zone Crowd Flow Intelligence."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vision.analytics import CrowdAnalyticsEngine, FlowConfig, ZoneConfig


def _zone(zid: str, poly: list[list[float]], max_occ: int = 4, calibrated: bool = True) -> ZoneConfig:
    return ZoneConfig(
        id=zid,
        name=zid,
        zone_type="normal",
        polygon_norm=poly,
        area_sqm=10.0,
        max_occupancy=max_occ,
        density_limit=2.0,
        dwell_limit_sec=60,
        is_calibrated=calibrated,
    )


@pytest.fixture()
def flow_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_flow.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-flow-key-32-bytes")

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


def test_independent_zone_flow_isolation():
    z_left = _zone("left", [[0.0, 0.0], [0.45, 0.0], [0.45, 1.0], [0.0, 1.0]])
    z_right = _zone("right", [[0.55, 0.0], [1.0, 0.0], [1.0, 1.0], [0.55, 1.0]])
    eng = CrowdAnalyticsEngine(FlowConfig(persistence_frames=2))

    for step in range(4):
        t = float(step)
        tracks = [
            (1, 0.1 + step * 0.05, 0.5),
            (2, 0.1 + step * 0.05, 0.6),
            (3, 0.75, 0.5),
            (4, 0.80, 0.5),
            (5, 0.85, 0.5),
        ]
        zms, _ = eng.evaluate(tracks, [z_left, z_right], [], now=t)

    zm_map = {z.zone_id: z for z in zms}
    assert zm_map["left"].avg_speed > 0.02
    assert zm_map["left"].stationary_accumulation is False
    assert zm_map["right"].avg_speed == 0.0
    assert zm_map["right"].stationary_accumulation is True


def test_counterflow_and_noise_suppression():
    z = _zone("corridor", [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]], max_occ=10)
    eng = CrowdAnalyticsEngine(FlowConfig(ema_alpha=0.8, persistence_frames=3, counterflow_threshold=0.30))

    # Step 0: initialize positions
    eng.evaluate([(1, 0.2, 0.5), (2, 0.2, 0.6), (3, 0.8, 0.5)], [z], [], now=0.0)
    # Step 1: 1st counterflow frame -> suppressed because persistence_frames=3
    zms1, _ = eng.evaluate([(1, 0.3, 0.5), (2, 0.3, 0.6), (3, 0.7, 0.5)], [z], [], now=1.0)
    assert zms1[0].counterflow_detected is False
    # Steps 2..4: sustained counterflow -> triggers after persistence window
    zms_last = zms1
    for step in (2, 3, 4):
        zms_last, _ = eng.evaluate(
            [(1, 0.2 + step * 0.08, 0.5), (2, 0.2 + step * 0.08, 0.6), (3, 0.8 - step * 0.08, 0.5)],
            [z],
            [],
            now=float(step),
        )
    assert zms_last[0].counterflow_ratio >= 0.30
    assert zms_last[0].counterflow_detected is True


def test_persistent_congestion_and_bottleneck():
    z = _zone("gate", [[0.2, 0.2], [0.8, 0.2], [0.8, 0.8], [0.2, 0.8]], max_occ=4)
    eng = CrowdAnalyticsEngine(FlowConfig(ema_alpha=0.6, persistence_frames=3, congestion_occ_ratio=0.75, stagnation_speed_thresh=0.03))

    # Step 0: 2 enter from outside
    eng.evaluate([(1, 0.1, 0.5), (2, 0.1, 0.6), (3, 0.5, 0.5), (4, 0.5, 0.6)], [z], [], now=0.0)
    # Steps 1..6: all 4 remain stationary inside gate (occ=4/4=100%, net_flow > 0)
    zms = []
    for t in (1.0, 2.0, 3.0, 4.0, 5.0, 6.0):
        zms, _ = eng.evaluate([(1, 0.4, 0.5), (2, 0.4, 0.6), (3, 0.5, 0.5), (4, 0.5, 0.6)], [z], [], now=t)

    assert zms[0].zone_entries >= 2
    assert zms[0].net_flow > 0
    assert zms[0].persistent_congestion is True
    assert zms[0].bottleneck_detected is True


def test_flow_confidence_reflects_calibration_and_reliability():
    z_cal = _zone("cal", [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]], calibrated=True)
    z_uncal = _zone("uncal", [[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]], calibrated=False)
    eng = CrowdAnalyticsEngine()
    zms, _ = eng.evaluate([(1, 0.5, 0.5), (2, 0.5, 0.5), (3, 0.5, 0.5)], [z_cal, z_uncal], [], now=1.0, reliability=0.8)
    assert zms[0].flow_confidence > zms[1].flow_confidence
    assert zms[0].flow_confidence == 0.8
    assert zms[1].flow_confidence == 0.6


def test_analytics_flow_endpoint(flow_client):
    tc, token = flow_client
    headers = {"Authorization": f"Bearer {token}"}
    res = tc.get("/api/v1/analytics/flow?window_hours=6", headers=headers)
    assert res.status_code == 200
    body = res.json()
    assert body["window_hours"] == 6
    assert isinstance(body["zones"], list)
    assert isinstance(body["history"], list)
