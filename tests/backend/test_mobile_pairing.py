"""Milestone 6 tests: Phone QR pairing, single-use token, GPS telemetry, JPEG frame ingest, and revocation."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m6.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-6-key-32b")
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


def test_mobile_qr_pairing_single_use_ingest_and_revoke(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Admin creates pairing QR
    pair_res = tc.post("/api/v1/mobile/pair", headers=headers)
    assert pair_res.status_code == 201
    pair = pair_res.json()
    assert pair["pair_token"].startswith("pair_")
    assert "<svg" in pair["qr_svg"]

    # 2. Phone connects with Pair token
    conn_res = tc.post(
        "/api/v1/mobile/connect",
        headers={"Authorization": f"Pair {pair['pair_token']}"},
        json={"device_name": "Gate B Phone"},
    )
    assert conn_res.status_code == 200
    conn = conn_res.json()
    assert conn["mount_type"] == "situational_view"
    cam_id = conn["camera_id"]
    ingest_token = conn["ingest_token"]

    # 3. Single-use enforcement: reusing pair token must fail
    reuse_res = tc.post(
        "/api/v1/mobile/connect",
        headers={"Authorization": f"Pair {pair['pair_token']}"},
        json={"device_name": "Rogue Phone"},
    )
    assert reuse_res.status_code == 401

    # 4. Phone sends GPS telemetry & JPEG frame
    tel_res = tc.post(
        f"/api/v1/mobile/{cam_id}/telemetry",
        headers={"Authorization": f"Bearer {ingest_token}"},
        json={"lat": 28.6139, "lng": 77.2090, "battery_pct": 85},
    )
    assert tel_res.status_code == 200

    ok, buf = cv2.imencode(".jpg", np.zeros((240, 320, 3), dtype=np.uint8))
    assert ok
    frame_res = tc.post(
        f"/api/v1/mobile/{cam_id}/frame",
        headers={"Authorization": f"Bearer {ingest_token}", "Content-Type": "image/jpeg"},
        content=buf.tobytes(),
    )
    assert frame_res.status_code == 200

    # 5. Admin revokes phone -> subsequent frame must be rejected
    rev_res = tc.post(f"/api/v1/mobile/{cam_id}/revoke", headers=headers)
    assert rev_res.status_code == 200

    after_rev = tc.post(
        f"/api/v1/mobile/{cam_id}/frame",
        headers={"Authorization": f"Bearer {ingest_token}", "Content-Type": "image/jpeg"},
        content=buf.tobytes(),
    )
    assert after_rev.status_code == 401
