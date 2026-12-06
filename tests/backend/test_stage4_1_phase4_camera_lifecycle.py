"""Stage 4.1 Phase 4: Camera lifecycle, URI decoding on restart, no duplicate workers, and disconnect count cleanup."""
from __future__ import annotations

import time
import uuid
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient


def test_restart_camera_worker_decodes_plain_and_enc_uris_without_duplicates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s41_p4.sqlite3"
    fernet_key = Fernet.generate_key().decode()
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage41-key-32bytes")
    monkeypatch.setenv("CS_ENCRYPTION_KEY", fernet_key)

    from backend.app.config import get_settings
    from backend.app import db as db_mod, vision_bridge as vb
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    get_settings.cache_clear()
    test_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app):
        from backend.app.models import Camera, CameraGroup, Venue
        from backend.app.security import encrypt_secret

        with db_mod.SessionLocal() as db:
            v = Venue(id=str(uuid.uuid4()), name="V4", code="V4")
            db.add(v)
            db.flush()
            g = CameraGroup(id=str(uuid.uuid4()), venue_id=v.id, name="G4", kind="floor")
            db.add(g)
            db.flush()
            c_plain = Camera(id=str(uuid.uuid4()), name="PlainCam", source_type="file", source_uri_enc="plain:samples/demo_crowd.mp4", group_id=g.id)
            c_enc = Camera(id=str(uuid.uuid4()), name="EncCam", source_type="file", source_uri_enc="enc:" + encrypt_secret("samples/demo_crowd.mp4"), group_id=g.id)
            db.add_all([c_plain, c_enc])
            db.commit()
            plain_id, enc_id = c_plain.id, c_enc.id

        try:
            with db_mod.SessionLocal() as db:
                assert vb.restart_camera_worker(db, plain_id) is True
                assert vb.restart_camera_worker(db, plain_id) is True
                assert vb.restart_camera_worker(db, enc_id) is True
                with vb._lock:
                    assert len(vb._workers) == 2
                    assert vb._workers[plain_id].source_uri == "samples/demo_crowd.mp4"
                    assert vb._workers[enc_id].source_uri == "samples/demo_crowd.mp4"
        finally:
            vb.stop_all_workers()


def test_disconnect_and_staleness_clears_tracks_count_and_zones():
    from vision.analytics import ZoneMetrics
    from vision.pipeline import CameraStreamWorker, MobileCameraWorker, TrackedPerson

    w = CameraStreamWorker(camera_id="cam-off", source_type="file", source_uri="nonexistent.mp4")
    w.metrics.status = "online"
    w.metrics.fps = 12.0
    w.metrics.tracks_count = 5
    w.metrics.tracks = [TrackedPerson(track_id=1, bbox=(0.0, 0.0, 10.0, 10.0), confidence=0.9)]
    w.metrics.zones = [ZoneMetrics(zone_id="z1", name="Z1", zone_type="normal", occupancy=5, density_sqm=1.0, avg_speed=0.2, max_dwell_sec=1.0, is_calibrated=True, risk_level="normal")]
    w._reset_tracking_state()
    assert w.metrics.status == "offline"
    assert w.metrics.fps == 0.0
    assert w.metrics.tracks_count == 0
    assert w.metrics.tracks == []
    assert w.metrics.zones == []

    mw = MobileCameraWorker(camera_id="mob-off")
    mw.metrics.status = "online"
    mw.metrics.tracks_count = 3
    mw._last_frame_mono = time.monotonic() - 20.0
    mw.check_staleness(timeout_sec=10.0)
    assert mw.metrics.status == "offline"
    assert mw.metrics.tracks_count == 0
    assert mw.metrics.tracks == []
