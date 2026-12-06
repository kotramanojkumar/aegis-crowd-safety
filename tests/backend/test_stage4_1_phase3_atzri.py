"""Stage 4.1 Phase 3: ATZRI environment wiring, MobileCameraWorker risk, and decoupled intelligence sampling tests."""
from __future__ import annotations

import time
import uuid
from types import SimpleNamespace
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient


def test_mobile_worker_atzri_and_environment_wiring():
    from vision.analytics import ZoneConfig, ZoneMetrics
    from vision.atzri import EnvironmentSignal
    from vision.pipeline import MobileCameraWorker

    env_state = {"sig": EnvironmentSignal(available=True, stale=False, source="open-meteo", heat_index_c=40.0, us_aqi=180, quality=1.0)}
    worker = MobileCameraWorker(camera_id="mob-test", env_provider=lambda: env_state["sig"])
    worker.update_geometry(
        zones=[
            ZoneConfig(
                id="z-mob",
                name="Mobile Zone",
                zone_type="restricted",
                polygon_norm=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
                max_occupancy=5,
                density_limit=2.0,
                dwell_limit_sec=60,
                area_sqm=4.0,
                is_calibrated=True,
            )
        ],
        tripwires=[],
    )
    # Encode a blank BGR frame and push without loading YOLO (monkeypatch tracker)
    worker.tracker.detect_and_track = lambda frame: []
    ok, buf = cv2.imencode(".jpg", np.zeros((120, 160, 3), dtype=np.uint8))
    assert ok
    worker.push_jpeg(buf.tobytes())
    assert len(worker.metrics.zones) == 1
    zm: ZoneMetrics = worker.metrics.zones[0]
    assert zm.env_status == "fresh"
    assert zm.env_contribution > 0.0

    # Stale/missing environment must be explicit and never treated as zero risk silently
    env_state["sig"] = EnvironmentSignal(available=False, stale=True, quality=0.0)
    worker.push_jpeg(buf.tobytes())
    zm2 = worker.metrics.zones[0]
    assert zm2.env_status == "missing"
    assert zm2.env_contribution == 0.0
    assert any("missing" in r.lower() for r in zm2.atzri_reasons)


def test_decoupled_intelligence_background_sampling(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s41_p3.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage41-key-32bytes")

    from backend.app.config import get_settings
    from backend.app import db as db_mod, routes_ai, vision_bridge as vb
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from vision.analytics import ZoneMetrics

    get_settings.cache_clear()
    test_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app):
        from backend.app.models import Camera, CameraGroup, Venue, Zone

        with db_mod.SessionLocal() as db:
            v = Venue(id=str(uuid.uuid4()), name="V3", code="V3")
            db.add(v)
            db.flush()
            g = CameraGroup(id=str(uuid.uuid4()), venue_id=v.id, name="G3", kind="floor")
            db.add(g)
            db.flush()
            c = Camera(id=str(uuid.uuid4()), name="C3", source_type="file", source_uri_enc="", group_id=g.id)
            db.add(c)
            db.flush()
            z = Zone(id=str(uuid.uuid4()), camera_id=c.id, name="Z3", polygon_norm=[[0, 0], [1, 0], [1, 1], [0, 1]])
            db.add(z)
            db.commit()
            cam_id, zid = c.id, z.id

        fake_w = SimpleNamespace(
            metrics=SimpleNamespace(
                status="online",
                last_frame_ts=time.monotonic(),
                fps=15.0,
                inference_ms=30.0,
                tracks_count=3,
                tracks=[],
                zones=[
                    ZoneMetrics(
                        zone_id=zid,
                        name="Z3",
                        zone_type="normal",
                        occupancy=3,
                        density_sqm=0.5,
                        avg_speed=0.5,
                        max_dwell_sec=1.0,
                        is_calibrated=True,
                        risk_level="normal",
                    )
                ],
                tripwires=[],
            ),
            stop=lambda: None,
        )
        routes_ai._LAST_INTEL_SAMPLE.clear()
        with vb._lock:
            vb._workers.clear()
            vb._workers[cam_id] = fake_w
        try:
            with db_mod.SessionLocal() as db:
                count = routes_ai.record_zone_intelligence_samples(db, min_interval_sec=5.0)
                assert count == 1
                # Second call inside min_interval_sec is throttled
                assert routes_ai.record_zone_intelligence_samples(db, min_interval_sec=5.0) == 0
                assert zid in routes_ai._PREDICTOR._history
        finally:
            with vb._lock:
                vb._workers.clear()
