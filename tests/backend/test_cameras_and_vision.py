"""Milestone 2 tests: Camera CRUD, credential redaction, video upload, stream test, and MJPEG frame output."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m2.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-2-key")
    monkeypatch.setenv("CS_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
    monkeypatch.setenv("CS_MEDIA_DIR", str(tmp_path / "media"))

    from backend.app.config import get_settings
    from backend.app import db as db_mod
    from backend.app import security as sec_mod
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    get_settings.cache_clear()
    sec_mod._login_attempts.clear()

    test_engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as tc:
        res = tc.post(
            "/api/v1/auth/setup",
            json={"username": "operator", "password": "strong-password-123", "venue_name": "M2 Station"},
        )
        token = res.json()["access_token"]
        yield tc, token

    test_engine.dispose()
    get_settings.cache_clear()


def test_camera_crud_and_credential_redaction(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    create_res = tc.post(
        "/api/v1/cameras",
        headers=headers,
        json={
            "name": "North Gate RTSP",
            "source_type": "rtsp",
            "source_uri": "rtsp://admin:supersecret@10.0.0.5:554/h264",
            "floor_label": "Concourse",
        },
    )
    assert create_res.status_code == 201
    cam = create_res.json()
    assert "supersecret" not in cam["source_uri_redacted"]
    assert "***:***@" in cam["source_uri_redacted"]

    patch_res = tc.patch(f"/api/v1/cameras/{cam['id']}", headers=headers, json={"name": "North Gate Main"})
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "North Gate Main"

    list_res = tc.get("/api/v1/cameras", headers=headers)
    assert list_res.status_code == 200
    assert len(list_res.json()["items"]) == 1

    del_res = tc.delete(f"/api/v1/cameras/{cam['id']}", headers=headers)
    assert del_res.status_code == 204


def test_demo_file_camera_test_and_mjpeg_stream(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}
    sample_clip = Path("samples/demo_crowd.mp4")
    assert sample_clip.exists()

    create_res = tc.post(
        "/api/v1/cameras",
        headers=headers,
        json={
            "name": "Demo Clip Cam",
            "source_type": "file",
            "source_uri": str(sample_clip),
        },
    )
    assert create_res.status_code == 201
    cam_id = create_res.json()["id"]

    test_res = tc.post(f"/api/v1/cameras/{cam_id}/test", headers=headers)
    assert test_res.status_code == 200
    body = test_res.json()
    assert body["ok"] is True
    assert body["probe"]["width"] == 640
    assert body["probe"]["height"] == 360

    # Verify MJPEG stream yields at least one JPEG frame
    with tc.stream("GET", f"/api/v1/cameras/{cam_id}/stream?token={token}") as stream_res:
        assert stream_res.status_code == 200
        assert "multipart/x-mixed-replace" in stream_res.headers["content-type"]
        chunk = next(stream_res.iter_bytes())
        assert b"--frame" in chunk or b"\xff\xd8" in chunk

    tc.delete(f"/api/v1/cameras/{cam_id}", headers=headers)


def test_video_upload_validation(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}
    bad_res = tc.post(
        "/api/v1/cameras/upload",
        headers=headers,
        files={"file": ("evil.exe", b"MZ...", "application/octet-stream")},
    )
    assert bad_res.status_code == 400
