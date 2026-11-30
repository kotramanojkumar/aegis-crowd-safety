"""Unit tests for Phase 2 backend phone-pairing and telemetry ingestion."""

from __future__ import annotations

import base64
import hashlib
from datetime import datetime, timedelta, timezone
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient

from backend.auth import create_access_token
from backend.contracts import Role
from backend.main import app
from backend.pairing import (
    PairingTokenExpiredError,
    PairingTokenStore,
    get_pairing_store,
)
from backend.telemetry_ingest import get_telemetry_buffer


def _auth_headers(role: Role, username: str = "test-user") -> dict[str, str]:
    token = create_access_token(
        sub=f"user-{role.value}",
        username=username,
        role=role,
    )
    return {"Authorization": f"Bearer {token}"}


def _make_jpeg_bytes(width: int = 1280, height: int = 720) -> bytes:
    img = np.zeros((height, width, 3), dtype=np.uint8)
    img[:, :, 1] = 180  # green test frame
    ok, encoded = cv2.imencode(".jpg", img)
    assert ok
    return encoded.tobytes()


@pytest.fixture(autouse=True)
def _reset_phase2_state() -> None:
    get_pairing_store().clear()
    get_telemetry_buffer().clear()
    app.dependency_overrides.clear()
    yield
    get_pairing_store().clear()
    get_telemetry_buffer().clear()
    app.dependency_overrides.clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_pair_qr_rbac_enforced_and_token_hashed(client: TestClient) -> None:
    # Unauthenticated -> 401
    resp = client.post("/api/v1/cameras/pair-qr")
    assert resp.status_code == 401

    # Disallowed roles -> 403
    for role in (Role.security, Role.medical, Role.volunteer):
        resp = client.post("/api/v1/cameras/pair-qr", headers=_auth_headers(role))
        assert resp.status_code == 403

    # Allowed roles: admin and supervisor -> 200
    for role in (Role.admin, Role.supervisor):
        resp = client.post(
            "/api/v1/cameras/pair-qr",
            headers=_auth_headers(role),
            json={"camera_id": f"cam-{role.value}", "lan_ip": "192.168.1.42", "port": 8443},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["camera_id"] == f"cam-{role.value}"
        assert data["expires_in_seconds"] == 300
        assert len(data["token"]) >= 40
        assert data["pairing_url"] == f"https://192.168.1.42:8443/pair?token={data['token']}"

        # Verify raw token is NOT stored; only SHA-256 hash is stored.
        store = get_pairing_store()
        expected_hash = hashlib.sha256(data["token"].encode("utf-8")).hexdigest()
        assert data["token"] not in store._tokens
        assert expected_hash in store._tokens


def test_pairing_one_use_redemption_and_replay_rejection(client: TestClient) -> None:
    qr_resp = client.post(
        "/api/v1/cameras/pair-qr",
        headers=_auth_headers(Role.admin),
        json={"camera_id": "cam-gate-1"},
    )
    assert qr_resp.status_code == 200
    token = qr_resp.json()["token"]

    # First redemption succeeds
    redeem_1 = client.post(f"/api/v1/cameras/pair/{token}/redeem")
    assert redeem_1.status_code == 200
    body = redeem_1.json()
    assert body["camera_id"] == "cam-gate-1"
    assert body["upload_endpoint"] == "/api/v1/cameras/cam-gate-1/phone-frame"
    assert body["camera_token"]

    # Replay attempt is rejected with 410 Gone
    redeem_2 = client.post(f"/api/v1/cameras/pair/{token}/redeem")
    assert redeem_2.status_code == 410

    # Unknown token is rejected with 401 Unauthorized
    unknown = client.post("/api/v1/cameras/pair/nonexistent-token/redeem")
    assert unknown.status_code == 401


def test_pairing_expired_token_rejected(client: TestClient) -> None:
    store = PairingTokenStore(ttl_seconds=300)
    t0 = datetime(2026, 11, 30, 10, 0, 0, tzinfo=timezone.utc)
    _, raw_token, _ = store.issue_token(camera_id="cam-exp", now=t0)

    # Direct store check past 300s TTL
    with pytest.raises(PairingTokenExpiredError):
        store.redeem(raw_token, now=t0 + timedelta(seconds=301))

    # Endpoint check with expired token in store
    expired_store = PairingTokenStore(ttl_seconds=300)
    _, expired_raw, _ = expired_store.issue_token(
        camera_id="cam-exp-http",
        now=datetime.now(timezone.utc) - timedelta(seconds=305),
    )
    app.dependency_overrides[get_pairing_store] = lambda: expired_store
    resp = client.post(f"/api/v1/cameras/pair/{expired_raw}/redeem")
    assert resp.status_code == 410


def test_phone_frame_upload_in_ram_and_gps_consent(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.chdir(tmp_path)

    qr_resp = client.post(
        "/api/v1/cameras/pair-qr",
        headers=_auth_headers(Role.supervisor),
        json={"camera_id": "cam-phone-1"},
    )
    token = qr_resp.json()["token"]
    redeem_resp = client.post(f"/api/v1/cameras/pair/{token}/redeem")
    camera_token = redeem_resp.json()["camera_token"]
    upload_url = redeem_resp.json()["upload_endpoint"]

    jpeg_bytes = _make_jpeg_bytes(width=1280, height=720)
    b64_frame = base64.b64encode(jpeg_bytes).decode("ascii")

    # Missing bearer -> 401
    unauth = client.post(upload_url, json={"frame_b64": b64_frame, "gps_consent": False})
    assert unauth.status_code == 401

    # Mismatched camera_id -> 403
    wrong_cam = client.post(
        "/api/v1/cameras/other-cam/phone-frame",
        headers={"Authorization": f"Bearer {camera_token}"},
        json={"frame_b64": b64_frame, "gps_consent": False},
    )
    assert wrong_cam.status_code == 403

    # Base64 JSON with gps_consent=False -> clears lat/lon, resizes width to 640px, no files written
    res_no_gps = client.post(
        upload_url,
        headers={"Authorization": f"Bearer {camera_token}"},
        json={
            "frame_b64": b64_frame,
            "lat": 12.9716,
            "lon": 77.5946,
            "gps_consent": False,
        },
    )
    assert res_no_gps.status_code == 200
    body_no_gps = res_no_gps.json()
    assert body_no_gps["width"] == 640
    assert body_no_gps["height"] == 360
    assert body_no_gps["lat"] is None
    assert body_no_gps["lon"] is None
    assert body_no_gps["gps_consent"] is False
    assert body_no_gps["persisted"] is False
    assert "camera/site location only" in body_no_gps["gps_scope_note"]
    assert list(tmp_path.iterdir()) == []

    # Multipart upload with gps_consent=True -> retains camera/site lat/lon, still no files written
    res_with_gps = client.post(
        upload_url,
        headers={"Authorization": f"Bearer {camera_token}"},
        files={"file": ("frame.jpg", jpeg_bytes, "image/jpeg")},
        data={"lat": "12.9716", "lon": "77.5946", "gps_consent": "true"},
    )
    assert res_with_gps.status_code == 200
    body_with_gps = res_with_gps.json()
    assert body_with_gps["width"] == 640
    assert body_with_gps["lat"] == pytest.approx(12.9716)
    assert body_with_gps["lon"] == pytest.approx(77.5946)
    assert body_with_gps["gps_consent"] is True
    assert list(tmp_path.iterdir()) == []


def test_telemetry_count_ingestion_and_latest(client: TestClient) -> None:
    payload_sim = {
        "zone_id": "zone-north-gate",
        "camera_id": "cam-sim-1",
        "ts": "2026-11-30T10:15:00Z",
        "person_count": 42,
        "uncertainty_low": 38.0,
        "uncertainty_high": 46.0,
        "density_p_m2": 1.75,
        "correction_source": None,
        "is_simulated": True,
    }

    # Unauthenticated -> 401
    assert client.post("/api/v1/telemetry/counts", json=payload_sim).status_code == 401
    assert client.get("/api/v1/telemetry/latest").status_code == 401

    # Disallowed role (volunteer, medical) -> 403 on POST
    for role in (Role.volunteer, Role.medical):
        resp = client.post(
            "/api/v1/telemetry/counts",
            headers=_auth_headers(role),
            json=payload_sim,
        )
        assert resp.status_code == 403

    # Allowed role (security) -> 202 Accepted preserving zone_id and is_simulated
    ingest_resp = client.post(
        "/api/v1/telemetry/counts",
        headers=_auth_headers(Role.security),
        json=payload_sim,
    )
    assert ingest_resp.status_code == 202
    ack = ingest_resp.json()
    assert ack["zone_id"] == "zone-north-gate"
    assert ack["is_simulated"] is True

    # Authenticated user (e.g. volunteer) can read latest telemetry
    latest_resp = client.get(
        "/api/v1/telemetry/latest",
        headers=_auth_headers(Role.volunteer),
    )
    assert latest_resp.status_code == 200
    latest = latest_resp.json()
    assert latest["count"] == 1
    assert latest["zones"]["zone-north-gate"]["person_count"] == 42
    assert latest["zones"]["zone-north-gate"]["is_simulated"] is True
