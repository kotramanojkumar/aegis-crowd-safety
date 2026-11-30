"""Integration tests for Phase 4 camera homography calibration and hybrid telemetry."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from backend.contracts import Role
from backend.database import get_repository
from backend.main import _USER_STORE, app
from backend.pairing import get_pairing_store
from backend.telemetry_ingest import get_telemetry_buffer
from backend.ws import get_ws_manager


@pytest.fixture(autouse=True)
def _reset_state() -> None:
    get_repository().clear()
    get_telemetry_buffer().clear()
    get_pairing_store().clear()
    get_ws_manager().clear()
    _USER_STORE.clear()
    app.dependency_overrides.clear()
    yield
    get_repository().clear()
    get_telemetry_buffer().clear()
    get_pairing_store().clear()
    get_ws_manager().clear()
    _USER_STORE.clear()
    app.dependency_overrides.clear()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _login_as(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _seed_zone_and_camera(client: TestClient, admin_headers: dict[str, str]) -> tuple[str, str]:
    zone_resp = client.post(
        "/api/v1/zones",
        headers=admin_headers,
        json={
            "code": "ghat-cal-1",
            "name": "Calibration Test Ghat",
            "zone_type": "entry",
            "capacity": 200,
            "area_m2": 100.0,
        },
    )
    assert zone_resp.status_code == 201, zone_resp.text
    zone_id = zone_resp.json()["id"]

    cam_resp = client.post(
        "/api/v1/cameras",
        headers=admin_headers,
        json={
            "zone_id": zone_id,
            "code": "cam-cal-1",
            "name": "Calibration Camera 1",
            "lat": 25.3065,
            "lon": 83.0104,
            "source_type": "RTSP",
            "source_uri": "rtsp://192.168.1.50:554/stream",
            "is_simulated": False,
        },
    )
    assert cam_resp.status_code == 201, cam_resp.text
    camera_id = cam_resp.json()["id"]
    return zone_id, camera_id


_VALID_RECTANGLE_POINTS = [
    {"image_x": 100.0, "image_y": 100.0, "ground_x_m": 0.0, "ground_y_m": 0.0},
    {"image_x": 500.0, "image_y": 100.0, "ground_x_m": 10.0, "ground_y_m": 0.0},
    {"image_x": 500.0, "image_y": 400.0, "ground_x_m": 10.0, "ground_y_m": 8.0},
    {"image_x": 100.0, "image_y": 400.0, "ground_x_m": 0.0, "ground_y_m": 8.0},
]


def test_calibration_rbac_enforcement(client: TestClient) -> None:
    role_passwords = {
        Role.admin: ("admin", "dev-admin-pass"),
        Role.supervisor: ("supervisor", "dev-supervisor-pass"),
        Role.security: ("security", "dev-security-pass"),
        Role.medical: ("medical", "dev-medical-pass"),
        Role.volunteer: ("volunteer", "dev-volunteer-pass"),
    }
    headers_by_role = {
        role: _login_as(client, username, password)
        for role, (username, password) in role_passwords.items()
    }

    _, camera_id = _seed_zone_and_camera(client, headers_by_role[Role.admin])

    # Unauthenticated -> 401
    assert (
        client.post(
            f"/api/v1/cameras/{camera_id}/calibrate",
            json={"points": _VALID_RECTANGLE_POINTS},
        ).status_code
        == 401
    )
    assert client.get(f"/api/v1/cameras/{camera_id}/calibration").status_code == 401

    # Disallowed roles -> 403 on POST calibrate
    for disallowed in (Role.security, Role.medical, Role.volunteer):
        resp = client.post(
            f"/api/v1/cameras/{camera_id}/calibrate",
            headers=headers_by_role[disallowed],
            json={"points": _VALID_RECTANGLE_POINTS},
        )
        assert resp.status_code == 403

    # Allowed roles (admin, supervisor) -> 200 on POST calibrate
    for allowed in (Role.supervisor, Role.admin):
        resp = client.post(
            f"/api/v1/cameras/{camera_id}/calibrate",
            headers=headers_by_role[allowed],
            json={"points": _VALID_RECTANGLE_POINTS},
        )
        assert resp.status_code == 200, resp.text

    # Any authenticated role -> 200 on GET calibration
    for role in Role:
        resp = client.get(
            f"/api/v1/cameras/{camera_id}/calibration",
            headers=headers_by_role[role],
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["is_calibrated"] is True


def test_calibration_validation_and_persistence(client: TestClient) -> None:
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    _, camera_id = _seed_zone_and_camera(client, admin_headers)

    # Initial calibration state is uncalibrated
    initial = client.get(
        f"/api/v1/cameras/{camera_id}/calibration",
        headers=admin_headers,
    )
    assert initial.status_code == 200
    assert initial.json() == {
        "camera_id": camera_id,
        "is_calibrated": False,
        "homography_matrix": None,
    }

    # Fewer than 4 points -> 422
    too_few = client.post(
        f"/api/v1/cameras/{camera_id}/calibrate",
        headers=admin_headers,
        json={"points": _VALID_RECTANGLE_POINTS[:3]},
    )
    assert too_few.status_code == 422

    # Collinear/degenerate points -> 422
    collinear = client.post(
        f"/api/v1/cameras/{camera_id}/calibrate",
        headers=admin_headers,
        json={
            "points": [
                {"image_x": 0.0, "image_y": 0.0, "ground_x_m": 0.0, "ground_y_m": 0.0},
                {"image_x": 100.0, "image_y": 100.0, "ground_x_m": 1.0, "ground_y_m": 0.0},
                {"image_x": 200.0, "image_y": 200.0, "ground_x_m": 1.0, "ground_y_m": 1.0},
                {"image_x": 300.0, "image_y": 300.0, "ground_x_m": 0.0, "ground_y_m": 1.0},
            ]
        },
    )
    assert collinear.status_code == 422

    # Valid 4-point rectangle computes 3x3 matrix and persists is_calibrated=True
    cal_resp = client.post(
        f"/api/v1/cameras/{camera_id}/calibrate",
        headers=admin_headers,
        json={"points": _VALID_RECTANGLE_POINTS},
    )
    assert cal_resp.status_code == 200, cal_resp.text
    cal_data = cal_resp.json()
    assert cal_data["camera_id"] == camera_id
    assert cal_data["is_calibrated"] is True
    matrix = cal_data["homography_matrix"]
    assert isinstance(matrix, list) and len(matrix) == 3
    assert all(isinstance(row, list) and len(row) == 3 for row in matrix)

    # Persisted on GET calibration and CameraRecord in repository
    get_resp = client.get(
        f"/api/v1/cameras/{camera_id}/calibration",
        headers=admin_headers,
    )
    assert get_resp.status_code == 200
    assert get_resp.json()["is_calibrated"] is True
    assert get_resp.json()["homography_matrix"] == matrix

    cam_record = get_repository().get_camera(camera_id)
    assert cam_record is not None
    assert cam_record.is_calibrated is True
    assert cam_record.homography_matrix == matrix

    # Audit log entry recorded
    audit_resp = client.get("/api/v1/analytics/audit-logs", headers=admin_headers)
    assert audit_resp.status_code == 200
    actions = [entry["action"] for entry in audit_resp.json()["logs"]]
    assert "camera.calibrated" in actions

    # Non-existent camera -> 404
    assert (
        client.post(
            "/api/v1/cameras/missing-camera-id/calibrate",
            headers=admin_headers,
            json={"points": _VALID_RECTANGLE_POINTS},
        ).status_code
        == 404
    )


def test_phase4_hybrid_telemetry_count_ingestion(client: TestClient) -> None:
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    zone_id, camera_id = _seed_zone_and_camera(client, admin_headers)

    ts = datetime(2026, 11, 30, 10, 0, 0, tzinfo=timezone.utc).isoformat()
    payload = {
        "zone_id": zone_id,
        "camera_id": camera_id,
        "ts": ts,
        "person_count": 124,
        "uncertainty_low": 112.5,
        "uncertainty_high": 138.0,
        "density_p_m2": 1.24,
        "correction_source": "density_snapshot",
        "is_simulated": False,
    }

    ingest_resp = client.post(
        "/api/v1/telemetry/counts",
        headers=admin_headers,
        json=payload,
    )
    assert ingest_resp.status_code == 202, ingest_resp.text
    ack = ingest_resp.json()
    assert ack["status"] == "accepted"
    assert ack["zone_id"] == zone_id
    assert ack["is_simulated"] is False

    latest_resp = client.get("/api/v1/telemetry/latest", headers=admin_headers)
    assert latest_resp.status_code == 200
    latest_zone = latest_resp.json()["zones"][zone_id]
    assert latest_zone["person_count"] == 124
    assert latest_zone["uncertainty_low"] == pytest.approx(112.5)
    assert latest_zone["uncertainty_high"] == pytest.approx(138.0)
    assert latest_zone["density_p_m2"] == pytest.approx(1.24)
    assert latest_zone["correction_source"] == "density_snapshot"

    zone_record = get_repository().get_zone(zone_id)
    assert zone_record is not None
    assert zone_record.current_count == 124
    assert zone_record.density_p_m2 == pytest.approx(1.24)
