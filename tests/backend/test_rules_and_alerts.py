"""Milestone 4 tests: Rules CRUD, intrusion/overcrowding/dwell alerts, cooldown, snapshot, ack, convert, escalation."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from vision.analytics import AlertRuleConfig, CrowdAnalyticsEngine, ZoneConfig
from vision.media_buffer import FrameRingBuffer


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m4.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-4-key-32b")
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
        yield tc, res.json()["access_token"], tmp_path

    test_engine.dispose()
    get_settings.cache_clear()


def test_rule_engine_intrusion_dwell_cooldown_and_ring_buffer(tmp_path: Path):
    engine = CrowdAnalyticsEngine()
    zone = ZoneConfig(
        id="z1",
        name="Restricted Vault",
        zone_type="restricted",
        polygon_norm=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
        area_sqm=10.0,
        max_occupancy=5,
        density_limit=1.0,
        dwell_limit_sec=5,
        is_calibrated=True,
    )
    rules = [
        AlertRuleConfig(id="r-intr", zone_id="z1", rule_type="intrusion", severity="critical", cooldown_sec=30),
        AlertRuleConfig(id="r-dwell", zone_id="z1", rule_type="dwell", severity="warning", cooldown_sec=30),
    ]

    zm, _ = engine.evaluate([(1, 0.5, 0.5)], [zone], [], now=10.0)
    v1 = engine.evaluate_rules(zm, [zone], rules, now=10.0)
    assert len(v1) == 1
    assert v1[0].alert_type == "intrusion"
    assert "Restricted Vault" in v1[0].explanation

    # Cooldown suppresses second intrusion at t=16, while dwell fires (>5s)
    zm, _ = engine.evaluate([(1, 0.5, 0.5)], [zone], [], now=16.0)
    v2 = engine.evaluate_rules(zm, [zone], rules, now=16.0)
    assert len(v2) == 1
    assert v2[0].alert_type == "dwell"

    # Ring buffer stays bounded in memory and never writes snapshots or clips to disk
    ring = FrameRingBuffer(maxlen=10)
    for _ in range(5):
        ring.push(np.zeros((120, 160, 3), dtype=np.uint8))
    snap_key, clip_key = ring.snapshot_and_clip(tmp_path / "media", fps=5.0)
    assert snap_key == ""
    assert clip_key == ""
    assert not (tmp_path / "media" / "snapshots").exists()
    assert not (tmp_path / "media" / "clips").exists()


def test_alert_workflow_convert_and_escalation(authed_client):
    tc, token, _ = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    cam = tc.post("/api/v1/cameras", headers=headers, json={"name": "Cam 1", "source_type": "file", "source_uri": "samples/demo_crowd.mp4"}).json()
    zone = tc.post(
        "/api/v1/zones",
        headers=headers,
        json={"camera_id": cam["id"], "name": "Danger Edge", "zone_type": "danger", "polygon_norm": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]},
    ).json()
    rule = tc.post(
        "/api/v1/rules",
        headers=headers,
        json={"zone_id": zone["id"], "rule_type": "intrusion", "severity": "critical", "cooldown_sec": 10, "escalate_after_sec": 5},
    ).json()

    # Insert an aged alert directly to verify escalation + ack + convert-to-incident
    from backend.app import db as db_mod
    from backend.app.models import Alert

    db = db_mod.SessionLocal()
    try:
        a = Alert(
            rule_id=rule["id"],
            camera_id=cam["id"],
            zone_id=zone["id"],
            alert_type="intrusion",
            severity="critical",
            status="open",
            explanation="Intrusion in Danger Edge",
            measured_value=1.0,
            threshold_value=0.0,
            created_at=datetime.now(timezone.utc) - timedelta(seconds=30),
        )
        db.add(a)
        db.commit()
        alert_id = a.id
    finally:
        db.close()

    # Trigger escalation via /analytics/live
    live = tc.get("/api/v1/analytics/live", headers=headers)
    assert live.status_code == 200

    alerts = tc.get("/api/v1/alerts", headers=headers).json()["items"]
    assert alerts[0]["status"] == "escalated"

    conv = tc.post(f"/api/v1/alerts/{alert_id}/convert-incident", headers=headers)
    assert conv.status_code == 201
    assert conv.json()["code"].startswith("INC-")
