"""Part 1 tests: USB device probing, PUBLIC_BASE_URL QR generation, pairing diagnostics, and WS mobile ingest."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_p1.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-part-1-key-32bytes")
    monkeypatch.setenv("CS_MEDIA_DIR", str(tmp_path / "media"))
    monkeypatch.setenv("CS_PUBLIC_BASE_URL", "https://demo-tunnel.trycloudflare.com")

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


def test_usb_devices_probe_endpoint(authed_client, monkeypatch: pytest.MonkeyPatch):
    tc, token = authed_client
    from backend.app import routes_cameras

    monkeypatch.setattr(
        routes_cameras,
        "probe_usb_devices",
        lambda max_index=9: [{"index": 0, "name": "USB Camera 0", "backend": "dshow", "width": 640, "height": 480, "status": "ready"}],
    )
    res = tc.get("/api/v1/cameras/devices", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) == 1
    assert items[0]["backend"] == "dshow"
    assert items[0]["width"] == 640


def test_mobile_qr_public_url_diagnostics_and_ws_ingest(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    pair = tc.post("/api/v1/mobile/pair", headers=headers).json()
    assert pair["connect_url"].startswith("https://demo-tunnel.trycloudflare.com/connect?token=")
    assert "localhost" not in pair["connect_url"]

    # Phone opens /connect -> pair-status marks phone_page_opened
    ps = tc.get(f"/api/v1/mobile/pair-status?token={pair['pair_token']}")
    assert ps.status_code == 200

    conn = tc.post("/api/v1/mobile/connect", headers={"Authorization": f"Pair {pair['pair_token']}"}, json={"device_name": "Pixel 8"}).json()
    cam_id = conn["camera_id"]
    ingest_token = conn["ingest_token"]

    ok, buf = cv2.imencode(".jpg", np.zeros((240, 320, 3), dtype=np.uint8))
    assert ok
    with tc.websocket_connect(f"/ws/mobile/{cam_id}/ingest?token={ingest_token}") as ws:
        ws.send_bytes(buf.tobytes())
        ack = ws.receive_json()
        assert ack["ok"] is True

    assert tc.get("/api/v1/debug/pipeline").status_code == 401
    dbg = tc.get("/api/v1/debug/pipeline", headers=headers).json()
    pd = dbg["pairing_diagnostics"]
    assert pd["token_created"] is True
    assert pd["phone_page_opened"] is True
    assert pd["permissions_granted"] is True
    assert pd["first_frame_received"] is True
