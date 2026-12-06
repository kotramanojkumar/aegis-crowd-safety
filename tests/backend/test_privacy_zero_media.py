"""Stage 2.1 mandatory privacy regression tests: zero persistent camera media."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from vision.analytics import AlertRuleConfig, CrowdAnalyticsEngine, ZoneConfig
from vision.media_buffer import FrameRingBuffer
from vision.pipeline import CameraStreamWorker, MobileCameraWorker, TrackedPerson


@pytest.fixture()
def privacy_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_privacy.sqlite3"
    media_dir = tmp_path / "media"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-privacy-21-key-32b")
    monkeypatch.setenv("CS_MEDIA_DIR", str(media_dir))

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
        res = tc.post("/api/v1/auth/setup", json={"username": "admin", "password": "strong-password-123"})
        token = res.json()["access_token"]
        yield tc, token, media_dir

    test_engine.dispose()
    get_settings.cache_clear()


def test_1_2_3_alert_creation_and_manual_escalation_never_write_media(privacy_client, monkeypatch: pytest.MonkeyPatch):
    tc, token, media_dir = privacy_client
    headers = {"Authorization": f"Bearer {token}"}

    imwrite_calls: list = []
    videowriter_calls: list = []
    monkeypatch.setattr(cv2, "imwrite", lambda *a, **kw: imwrite_calls.append((a, kw)) or True)
    monkeypatch.setattr(cv2, "VideoWriter", lambda *a, **kw: videowriter_calls.append((a, kw)))

    cam = tc.post(
        "/api/v1/cameras",
        headers=headers,
        json={"name": "Gate 1", "source_type": "file", "source_uri": "samples/demo.mp4"},
    ).json()

    # Manual overcrowding escalation
    res = tc.post(
        "/api/v1/alerts/overcrowding",
        headers=headers,
        json={"camera_id": cam["id"], "occupancy": 25, "threshold": 10},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["snapshot_key"] == ""
    assert body["clip_key"] == ""
    assert imwrite_calls == []
    assert videowriter_calls == []
    assert not (media_dir / "snapshots").exists()
    assert not (media_dir / "clips").exists()


def test_4_camera_stream_worker_alert_writes_no_disk_media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    media_dir = tmp_path / "media"
    imwrite_calls: list = []
    videowriter_calls: list = []
    monkeypatch.setattr(cv2, "imwrite", lambda *a, **kw: imwrite_calls.append((a, kw)) or True)
    monkeypatch.setattr(cv2, "VideoWriter", lambda *a, **kw: videowriter_calls.append((a, kw)))

    captured_alerts: list[tuple[str, str, str, str]] = []
    worker = CameraStreamWorker(
        camera_id="cam-stream-1",
        source_type="file",
        source_uri="samples/demo.mp4",
        media_dir=str(media_dir),
        on_alert=lambda cid, v, sk, ck: captured_alerts.append((cid, v.alert_type, sk, ck)),
    )
    # Simulate frame + alert callback path via ring buffer
    frame = np.zeros((240, 320, 3), dtype=np.uint8)
    worker.ring.push(frame)
    snap, clip = worker.ring.snapshot_and_clip(media_dir, fps=10.0)
    assert (snap, clip) == ("", "")
    assert imwrite_calls == []
    assert videowriter_calls == []
    assert not (media_dir / "snapshots").exists()
    assert not (media_dir / "clips").exists()


def test_5_mobile_worker_alert_writes_no_disk_media(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    media_dir = tmp_path / "media"
    imwrite_calls: list = []
    videowriter_calls: list = []
    monkeypatch.setattr(cv2, "imwrite", lambda *a, **kw: imwrite_calls.append((a, kw)) or True)
    monkeypatch.setattr(cv2, "VideoWriter", lambda *a, **kw: videowriter_calls.append((a, kw)))

    captured: list[tuple[str, str, str, str]] = []
    worker = MobileCameraWorker(
        camera_id="mob-1",
        media_dir=str(media_dir),
        on_alert=lambda cid, v, sk, ck: captured.append((cid, v.alert_type, sk, ck)),
    )
    monkeypatch.setattr(
        worker.tracker,
        "detect_and_track",
        lambda frame: [TrackedPerson(track_id=1, bbox=(100, 80, 180, 200), confidence=0.92)],
    )
    zone = ZoneConfig(
        id="z-mob",
        name="Restricted Zone",
        zone_type="restricted",
        polygon_norm=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        area_sqm=25.0,
        max_occupancy=10,
        density_limit=2.0,
        dwell_limit_sec=60.0,
        is_calibrated=False,
    )
    rule = AlertRuleConfig(id="r-mob", zone_id="z-mob", rule_type="intrusion", severity="critical", cooldown_sec=0)
    worker.update_geometry([zone], [], [rule])

    ok, buf = cv2.imencode(".jpg", np.zeros((240, 320, 3), dtype=np.uint8))
    assert ok
    worker.push_jpeg(buf.tobytes())

    assert len(captured) == 1
    assert captured[0][2] == ""
    assert captured[0][3] == ""
    assert imwrite_calls == []
    assert videowriter_calls == []
    assert not (media_dir / "snapshots").exists()
    assert not (media_dir / "clips").exists()


def test_6_7_8_upload_endpoint_rejected_without_files_or_dirs(privacy_client):
    tc, token, media_dir = privacy_client
    headers = {"Authorization": f"Bearer {token}"}

    res = tc.post(
        "/api/v1/cameras/upload",
        headers=headers,
        files={"file": ("test.mp4", b"fake-video-bytes", "video/mp4")},
    )
    assert res.status_code == 410
    assert "privacy policy" in res.json()["detail"].lower()
    assert not (media_dir / "uploads").exists()
    assert not list(media_dir.glob("**/*")) if media_dir.exists() else True


def test_9_media_retrieval_blocks_camera_media_paths(privacy_client):
    tc, token, media_dir = privacy_client
    headers = {"Authorization": f"Bearer {token}"}

    for prefix in ("snapshots/2026/01/01/abc.jpg", "clips/2026/01/01/abc.mp4", "uploads/abc.mp4"):
        res = tc.get(f"/api/v1/media/{prefix}", headers=headers)
        assert res.status_code == 410


def test_10_live_mjpeg_streaming_works_in_memory(tmp_path: Path):
    media_dir = tmp_path / "media"
    worker = MobileCameraWorker(camera_id="mob-stream", media_dir=str(media_dir))
    worker._raw_frame = np.zeros((120, 160, 3), dtype=np.uint8)
    jpeg = worker.get_jpeg(show_boxes=True, blur_faces=True, show_zones=True)
    assert jpeg is not None
    assert jpeg[:2] == b"\xff\xd8"  # Valid JPEG SOI marker
    assert not media_dir.exists()


def test_11_detection_and_tracking_and_analytics_preserved():
    engine = CrowdAnalyticsEngine()
    zone = ZoneConfig(
        id="z1",
        name="Entry",
        zone_type="entry_exit",
        polygon_norm=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        area_sqm=25.0,
        max_occupancy=5,
        density_limit=2.0,
        dwell_limit_sec=60.0,
        is_calibrated=False,
    )
    zm, _ = engine.evaluate([(101, 0.5, 0.5), (102, 0.6, 0.6)], [zone], [], now=1.0)
    assert len(zm) == 1
    assert zm[0].occupancy == 2


def test_12_13_14_incidents_floorplans_and_text_pdf_attachments_preserved(privacy_client):
    tc, token, media_dir = privacy_client
    headers = {"Authorization": f"Bearer {token}"}

    # Alert -> Incident conversion
    alert = tc.post(
        "/api/v1/alerts/overcrowding",
        headers=headers,
        json={"occupancy": 30, "threshold": 10},
    ).json()
    conv = tc.post(f"/api/v1/alerts/{alert['id']}/convert-incident", headers=headers)
    assert conv.status_code == 201
    inc_id = conv.json()["incident_id"]

    # Text/PDF attachment on incident
    note_res = tc.post(
        f"/api/v1/incidents/{inc_id}/notes",
        headers=headers,
        data={"note": "Operator log"},
        files={"file": ("report.txt", b"safe operational note", "text/plain")},
    )
    assert note_res.status_code == 201
    att_key = note_res.json()["attachment_key"]
    assert att_key.startswith("attachments/")
    assert (media_dir / att_key).is_file()

    # Floor-plan upload on group
    grp = tc.post("/api/v1/groups", headers=headers, json={"name": "Main Hall", "kind": "floor"}).json()
    fp_res = tc.post(
        f"/api/v1/groups/{grp['id']}/floor-plan",
        headers=headers,
        files={"file": ("plan.png", b"\x89PNG\r\n\x1a\nfakepng", "image/png")},
    )
    assert fp_res.status_code == 200
    fp_key = fp_res.json()["floor_plan_image"]
    assert fp_key.startswith("floorplans/")
    assert (media_dir / fp_key).is_file()


def test_15_worker_shutdown_releases_in_memory_buffers(tmp_path: Path):
    frame = np.zeros((120, 160, 3), dtype=np.uint8)

    cam_worker = CameraStreamWorker(camera_id="c1", source_type="file", source_uri="samples/demo.mp4", media_dir=str(tmp_path))
    cam_worker.ring.push(frame)
    cam_worker._raw_frame = frame
    assert len(cam_worker.ring) == 1
    cam_worker.stop()
    assert len(cam_worker.ring) == 0
    assert cam_worker._raw_frame is None

    mob_worker = MobileCameraWorker(camera_id="m1", media_dir=str(tmp_path))
    mob_worker.ring.push(frame)
    mob_worker._raw_frame = frame
    assert len(mob_worker.ring) == 1
    mob_worker.stop()
    assert len(mob_worker.ring) == 0
    assert mob_worker._raw_frame is None
    assert mob_worker.get_jpeg() is None


def test_16_disabled_upload_never_invokes_multipart_or_spooled_temp_file(
    privacy_client, monkeypatch: pytest.MonkeyPatch
):
    import tempfile
    from starlette.requests import Request

    tc, token, media_dir = privacy_client
    headers = {"Authorization": f"Bearer {token}"}

    spool_calls: list = []
    form_calls: list = []
    orig_spool = tempfile.SpooledTemporaryFile
    orig_form = Request.form

    def tracked_spool(*args, **kwargs):
        spool_calls.append((args, kwargs))
        return orig_spool(*args, **kwargs)

    async def tracked_form(self, *args, **kwargs):
        form_calls.append(True)
        return await orig_form(self, *args, **kwargs)

    monkeypatch.setattr(tempfile, "SpooledTemporaryFile", tracked_spool)
    monkeypatch.setattr(Request, "form", tracked_form)

    res = tc.post(
        "/api/v1/cameras/upload",
        headers=headers,
        files={"file": ("clip.mp4", b"0" * 4096, "video/mp4")},
    )
    assert res.status_code == 410
    assert spool_calls == []
    assert form_calls == []
    assert not (media_dir / "uploads").exists()
