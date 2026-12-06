"""Tests for independent per-zone optical flow motion, ATZRI scoring/hysteresis, and alert episode grouping."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest

from vision.analytics import AlertViolation, ZoneConfig
from vision.atzri import ATZRIEngine
from vision.motion import PerZoneMotionAnalyzer


def test_per_zone_motion_isolation():
    analyzer = PerZoneMotionAnalyzer(flow_width=160)
    z_left = ZoneConfig("z-left", "Left", "normal", [[0.0, 0.0], [0.4, 0.0], [0.4, 1.0], [0.0, 1.0]], 10.0, 10, 2.0, 30, True)
    z_right = ZoneConfig("z-right", "Right", "normal", [[0.6, 0.0], [1.0, 0.0], [1.0, 1.0], [0.6, 1.0]], 10.0, 10, 2.0, 30, True)

    f1 = np.zeros((160, 240, 3), dtype=np.uint8)
    cv2.rectangle(f1, (10, 50), (40, 110), (255, 255, 255), -1)
    analyzer.analyze(f1, [z_left, z_right])

    # Move block only inside z-left; z-right stays completely static
    f2 = np.zeros((160, 240, 3), dtype=np.uint8)
    cv2.rectangle(f2, (28, 50), (58, 110), (255, 255, 255), -1)
    res = analyzer.analyze(f2, [z_left, z_right])

    assert res["z-left"].motion_magnitude > 0.2
    assert res["z-right"].motion_magnitude == 0.0
    assert res["z-right"].flow_inconsistency == 0.0


def test_atzri_scoring_hysteresis_and_reliability():
    engine = ATZRIEngine(ema_alpha=0.5, window_size=6)
    # Normal conditions -> LOW
    a1 = engine.assess_zone(
        zone_id="z1",
        zone_name="Concourse",
        zone_type="normal",
        occupancy=2,
        max_occupancy=20,
        density_sqm=0.2,
        density_limit=3.0,
        motion_anomaly=0.0,
        flow_inconsistency=0.0,
        reliability=1.0,
    )
    assert a1.level == "LOW"
    assert 0.0 <= a1.score < 25.0

    # High occupancy + restricted intrusion + motion anomaly -> escalates
    last = a1
    for _ in range(5):
        last = engine.assess_zone(
            zone_id="z1",
            zone_name="Restricted Gate",
            zone_type="restricted",
            occupancy=18,
            max_occupancy=20,
            density_sqm=2.9,
            density_limit=3.0,
            motion_anomaly=0.8,
            flow_inconsistency=0.7,
            reliability=1.0,
        )
    assert last.level in ("HIGH", "CRITICAL")
    assert len(last.reasons) >= 2

    # Missing detections (low reliability C=0.1) must NOT drop score immediately to zero
    low_rel = engine.assess_zone(
        zone_id="z1",
        zone_name="Restricted Gate",
        zone_type="restricted",
        occupancy=0,
        max_occupancy=20,
        density_sqm=0.0,
        density_limit=3.0,
        motion_anomaly=0.0,
        flow_inconsistency=0.0,
        reliability=0.1,
    )
    assert low_rel.score > 20.0


def test_alert_episode_grouping(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_episodes.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")

    from backend.app.config import get_settings
    from backend.app import db as db_mod
    from backend.app.models import Alert
    from backend.app.vision_bridge import _on_vision_alert
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    get_settings.cache_clear()
    test_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    db_mod.Base.metadata.create_all(bind=test_engine)

    v1 = AlertViolation("r1", "z1", "intrusion", "critical", 1.0, 0.0, "Intrusion 1")
    v2 = AlertViolation("r1", "z1", "intrusion", "critical", 3.0, 0.0, "Intrusion 3")
    _on_vision_alert("cam1", v1, "snap1.jpg", "")
    _on_vision_alert("cam1", v2, "snap2.jpg", "")

    db = db_mod.SessionLocal()
    try:
        rows = db.query(Alert).all()
        assert len(rows) == 1  # Grouped into a single episode
        assert rows[0].measured_value == 3.0
        assert rows[0].snapshot_key == ""
        assert rows[0].clip_key == ""
    finally:
        db.close()
        test_engine.dispose()
        get_settings.cache_clear()
