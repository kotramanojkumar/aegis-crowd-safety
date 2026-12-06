"""Stage 4.1 Phase 2: Historical OccupancySnapshot collection and analytics pipeline tests."""
from __future__ import annotations

import time
import uuid
from types import SimpleNamespace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def snap_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s41_p2.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage41-key-32bytes")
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
        yield tc, db_mod.SessionLocal


def test_phase2_snapshot_collection_dedup_stale_and_analytics(snap_env):
    client, SessionLocal = snap_env
    from backend.app import vision_bridge as vb
    from vision.analytics import ZoneMetrics
    from backend.app.models import AdminAccount, Camera, CameraGroup, OccupancySnapshot, Venue, Zone
    from backend.app.security import create_token, hash_password

    with SessionLocal() as db:
        v = Venue(id=str(uuid.uuid4()), name="Snap Venue", code="SV1")
        db.add(v)
        db.flush()
        g = CameraGroup(id=str(uuid.uuid4()), venue_id=v.id, name="SG1", kind="floor")
        db.add(g)
        db.flush()
        c_on = Camera(id=str(uuid.uuid4()), name="Cam On", source_type="file", source_uri_enc="", group_id=g.id)
        c_off = Camera(id=str(uuid.uuid4()), name="Cam Off", source_type="file", source_uri_enc="", group_id=g.id)
        db.add_all([c_on, c_off])
        db.flush()
        z1 = Zone(id=str(uuid.uuid4()), camera_id=c_on.id, name="Zone 1", polygon_norm=[[0, 0], [1, 0], [1, 1], [0, 1]])
        db.add(z1)
        admin = AdminAccount(
            id=str(uuid.uuid4()),
            username="snap_admin",
            password_hash=hash_password("Pass1234!"),
            role="super_admin",
            is_active=True,
        )
        db.add(admin)
        db.commit()
        cam_on_id, cam_off_id, zone_id, venue_id = c_on.id, c_off.id, z1.id, v.id

    fake_on = SimpleNamespace(
        metrics=SimpleNamespace(
            status="online",
            last_frame_ts=time.monotonic(),
            fps=15.0,
            inference_ms=42.0,
            tracks_count=7,
            tracks=[],
            zones=[
                ZoneMetrics(
                    zone_id=zone_id,
                    name="Zone 1",
                    zone_type="normal",
                    occupancy=7,
                    zone_entries=3,
                    zone_exits=1,
                    density_sqm=1.4,
                    avg_speed=0.8,
                    max_dwell_sec=2.0,
                    is_calibrated=True,
                    risk_level="normal",
                    motion_magnitude=0.2,
                    flow_inconsistency=0.1,
                )
            ],
            tripwires=[],
        ),
        stop=lambda: None,
    )
    fake_off = SimpleNamespace(
        metrics=SimpleNamespace(
            status="offline",
            last_frame_ts=time.monotonic(),
            fps=0.0,
            inference_ms=0.0,
            tracks_count=4,
            tracks=[],
            zones=[],
            tripwires=[],
        ),
        stop=lambda: None,
    )
    with vb._lock:
        vb._workers.clear()
        vb._last_snapshot_ts.clear()
        vb._workers[cam_on_id] = fake_on
        vb._workers[cam_off_id] = fake_off

    try:
        with SessionLocal() as db:
            written1 = vb.collect_occupancy_snapshots(db, min_interval_sec=30.0)
            assert written1 == 1
            # Duplicate call within 30s must write 0 rows
            written2 = vb.collect_occupancy_snapshots(db, min_interval_sec=30.0)
            assert written2 == 0
            # With min_interval_sec=0, writes another real measurement (never offline cam)
            written3 = vb.collect_occupancy_snapshots(db, min_interval_sec=0.0)
            assert written3 == 1
            rows = db.query(OccupancySnapshot).all()
            assert len(rows) == 2
            assert all(r.camera_id == cam_on_id and r.zone_id == zone_id and r.occupancy == 7 for r in rows)

        headers = {"Authorization": f"Bearer {create_token('snap_admin', 'access', 3600)}"}
        ov = client.get(f"/api/v1/analytics/overview?venue_id={venue_id}", headers=headers)
        assert ov.status_code == 200
        assert ov.json()["peak_occupancy"] == 7
        assert len(ov.json()["series"]) == 2

        fl = client.get(f"/api/v1/analytics/flow?venue_id={venue_id}", headers=headers)
        assert fl.status_code == 200
        assert len(fl.json()["history"]) == 2
    finally:
        with vb._lock:
            vb._workers.clear()
            vb._last_snapshot_ts.clear()
