"""Integration tests for Phase 3 Backend REST APIs, RBAC, repository, and WebSocket."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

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


def test_dev_seed_users_all_five_roles_and_rbac_enforcement(client: TestClient) -> None:
    role_passwords = {
        Role.admin: ("admin", "dev-admin-pass"),
        Role.supervisor: ("supervisor", "dev-supervisor-pass"),
        Role.security: ("security", "dev-security-pass"),
        Role.medical: ("medical", "dev-medical-pass"),
        Role.volunteer: ("volunteer", "dev-volunteer-pass"),
    }
    headers_by_role: dict[Role, dict[str, str]] = {}
    for role, (username, password) in role_passwords.items():
        headers = _login_as(client, username, password)
        me_resp = client.get("/api/v1/auth/me", headers=headers)
        assert me_resp.status_code == 200
        assert me_resp.json()["role"] == role.value
        headers_by_role[role] = headers

    # Unauthenticated -> 401
    assert client.get("/api/v1/zones").status_code == 401
    assert client.post("/api/v1/zones", json={}).status_code == 401
    assert client.get("/api/v1/analytics/audit-logs").status_code == 401

    # Zone creation: only admin and supervisor allowed (201); others 403
    zone_payload = {
        "code": "rbac-zone",
        "name": "RBAC Test Zone",
        "zone_type": "entry",
        "capacity": 100,
        "area_m2": 50.0,
    }
    for disallowed in (Role.security, Role.medical, Role.volunteer):
        resp = client.post("/api/v1/zones", headers=headers_by_role[disallowed], json=zone_payload)
        assert resp.status_code == 403

    for idx, allowed in enumerate((Role.admin, Role.supervisor)):
        payload = {**zone_payload, "code": f"rbac-zone-{idx}"}
        resp = client.post("/api/v1/zones", headers=headers_by_role[allowed], json=payload)
        assert resp.status_code == 201

    # Any authenticated role can list zones (200)
    for role in Role:
        resp = client.get("/api/v1/zones", headers=headers_by_role[role])
        assert resp.status_code == 200
        assert resp.json()["count"] == 2

    # Audit logs: only admin and supervisor allowed
    for disallowed in (Role.security, Role.medical, Role.volunteer):
        assert (
            client.get("/api/v1/analytics/audit-logs", headers=headers_by_role[disallowed]).status_code
            == 403
        )
    assert (
        client.get("/api/v1/analytics/audit-logs", headers=headers_by_role[Role.supervisor]).status_code
        == 200
    )


def test_zone_creation_capacity_alerts_and_ghat_seed(client: TestClient) -> None:
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    sec_headers = _login_as(client, "security", "dev-security-pass")

    # Create a zone with capacity 100
    z_resp = client.post(
        "/api/v1/zones",
        headers=admin_headers,
        json={
            "code": "north-gate",
            "name": "North Gate",
            "zone_type": "entry",
            "capacity": 100,
            "area_m2": 80.0,
        },
    )
    assert z_resp.status_code == 201
    zone_id = z_resp.json()["id"]

    # 79% -> normal
    t1 = client.post(
        "/api/v1/telemetry/counts",
        headers=sec_headers,
        json={
            "zone_id": zone_id,
            "camera_id": "cam-1",
            "ts": "2026-11-30T10:00:00Z",
            "person_count": 79,
            "uncertainty_low": 75.0,
            "uncertainty_high": 83.0,
            "density_p_m2": 0.99,
            "is_simulated": True,
        },
    )
    assert t1.status_code == 202
    assert t1.json()["alert_level"] == "normal"

    # 80% -> warning
    t2 = client.post(
        "/api/v1/telemetry/counts",
        headers=sec_headers,
        json={
            "zone_id": zone_id,
            "camera_id": "cam-1",
            "ts": "2026-11-30T10:01:00Z",
            "person_count": 80,
            "uncertainty_low": 76.0,
            "uncertainty_high": 84.0,
            "density_p_m2": 1.0,
            "is_simulated": True,
        },
    )
    assert t2.status_code == 202
    assert t2.json()["alert_level"] == "warning"

    # 78% -> hysteresis keeps warning until < 75%
    t_hyst = client.post(
        "/api/v1/telemetry/counts",
        headers=sec_headers,
        json={
            "zone_id": zone_id,
            "camera_id": "cam-1",
            "ts": "2026-11-30T10:01:30Z",
            "person_count": 78,
            "uncertainty_low": 74.0,
            "uncertainty_high": 82.0,
            "density_p_m2": 0.975,
            "is_simulated": True,
        },
    )
    assert t_hyst.status_code == 202
    assert t_hyst.json()["alert_level"] == "warning"

    # 100% -> critical
    t3 = client.post(
        "/api/v1/telemetry/counts",
        headers=sec_headers,
        json={
            "zone_id": zone_id,
            "camera_id": "cam-1",
            "ts": "2026-11-30T10:02:00Z",
            "person_count": 100,
            "uncertainty_low": 95.0,
            "uncertainty_high": 105.0,
            "density_p_m2": 1.25,
            "is_simulated": True,
        },
    )
    assert t3.status_code == 202
    assert t3.json()["alert_level"] == "critical"

    # Seed bathing-ghat scenario
    seed_resp = client.post("/api/v1/zones/seed-ghat", headers=admin_headers)
    assert seed_resp.status_code == 200
    seed_body = seed_resp.json()
    assert seed_body["scenario"] == "bathing-ghat"
    assert seed_body["is_simulated"] is True
    assert seed_body["zones_seeded"] == 4
    assert seed_body["cameras_seeded"] in (3, 4)


def test_camera_registration_rtsp_credential_redaction_and_delete_rbac(
    client: TestClient,
) -> None:
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    sup_headers = _login_as(client, "supervisor", "dev-supervisor-pass")

    z_resp = client.post(
        "/api/v1/zones",
        headers=admin_headers,
        json={
            "code": "cam-zone",
            "name": "Camera Zone",
            "zone_type": "general",
            "capacity": 100,
            "area_m2": 100.0,
        },
    )
    zone_id = z_resp.json()["id"]

    secret_pw = "SuperSecretRtspPass99!"
    cam_resp = client.post(
        "/api/v1/cameras",
        headers=sup_headers,
        json={
            "zone_id": zone_id,
            "code": "CAM-RTSP-1",
            "name": "Main Gate RTSP",
            "lat": 12.9716,
            "lon": 77.5946,
            "source_type": "RTSP",
            "source_uri": f"rtsp://camadmin:{secret_pw}@192.168.10.50:554/stream1",
            "is_simulated": False,
        },
    )
    assert cam_resp.status_code == 201
    cam_data = cam_resp.json()
    assert secret_pw not in cam_data["source_uri"]
    assert "camadmin" not in cam_data["source_uri"]
    assert cam_data["source_uri"] == "rtsp://***:***@192.168.10.50:554/stream1"

    # GET /api/v1/cameras never leaks credentials
    list_resp = client.get("/api/v1/cameras", headers=sup_headers)
    assert list_resp.status_code == 200
    assert secret_pw not in list_resp.text
    assert list_resp.json()["cameras"][0]["source_uri"] == "rtsp://***:***@192.168.10.50:554/stream1"

    # Supervisor cannot delete camera (admin only -> 403)
    cam_id = cam_data["id"]
    assert client.delete(f"/api/v1/cameras/{cam_id}", headers=sup_headers).status_code == 403
    assert client.delete(f"/api/v1/cameras/{cam_id}", headers=admin_headers).status_code == 200


def test_incident_fsm_transitions_and_invalid_rejection(client: TestClient) -> None:
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    sec_headers = _login_as(client, "security", "dev-security-pass")
    vol_headers = _login_as(client, "volunteer", "dev-volunteer-pass")

    z_resp = client.post(
        "/api/v1/zones",
        headers=admin_headers,
        json={
            "code": "inc-zone",
            "name": "Incident Zone",
            "zone_type": "water_edge",
            "capacity": 120,
            "area_m2": 60.0,
        },
    )
    zone_id = z_resp.json()["id"]

    # Volunteer cannot create incidents -> 403
    assert (
        client.post(
            "/api/v1/incidents",
            headers=vol_headers,
            json={"zone_id": zone_id, "severity": "high", "title": "Crowd surge"},
        ).status_code
        == 403
    )

    # Security creates incident -> Created
    inc_resp = client.post(
        "/api/v1/incidents",
        headers=sec_headers,
        json={
            "zone_id": zone_id,
            "severity": "high",
            "title": "Water-edge bottleneck",
            "description": "Density spike near steps",
        },
    )
    assert inc_resp.status_code == 201
    inc_id = inc_resp.json()["id"]
    assert inc_resp.json()["status"] == "Created"

    # Invalid transition: Created -> Resolved or Created -> Assigned rejected with 409
    assert client.post(f"/api/v1/incidents/{inc_id}/resolve", headers=sec_headers).status_code == 409
    assert (
        client.post(
            f"/api/v1/incidents/{inc_id}/assign",
            headers=sec_headers,
            json={"responder_id": "resp-1"},
        ).status_code
        == 409
    )

    # Valid FSM: Created -> Acknowledged -> Assigned -> Resolved
    ack_resp = client.post(f"/api/v1/incidents/{inc_id}/ack", headers=sec_headers)
    assert ack_resp.status_code == 200
    assert ack_resp.json()["status"] == "Acknowledged"

    assign_resp = client.post(
        f"/api/v1/incidents/{inc_id}/assign",
        headers=sec_headers,
        json={"responder_id": "resp-1"},
    )
    assert assign_resp.status_code == 200
    assert assign_resp.json()["status"] == "Assigned"
    assert assign_resp.json()["assigned_responder_id"] == "resp-1"

    resolve_resp = client.post(f"/api/v1/incidents/{inc_id}/resolve", headers=sec_headers)
    assert resolve_resp.status_code == 200
    assert resolve_resp.json()["status"] == "Resolved"
    assert resolve_resp.json()["resolved_at"] is not None

    # Invalid transition from Resolved -> Acknowledged rejected with 409
    assert client.post(f"/api/v1/incidents/{inc_id}/ack", headers=sec_headers).status_code == 409


def test_responder_gps_consent_and_availability(client: TestClient) -> None:
    sup_headers = _login_as(client, "supervisor", "dev-supervisor-pass")
    med_headers = _login_as(client, "medical", "dev-medical-pass")

    create_resp = client.post(
        "/api/v1/responders",
        headers=sup_headers,
        json={
            "username": "med-unit-1",
            "full_name": "Dr. Asha Rao",
            "role": "medical",
            "gps_consent": False,
            "lat": 12.9716,
            "lon": 77.5946,
            "is_available": False,
        },
    )
    assert create_resp.status_code == 201
    resp_data = create_resp.json()
    resp_id = resp_data["id"]
    # Consent False at creation -> coordinates cleared
    assert resp_data["lat"] is None
    assert resp_data["lon"] is None
    assert resp_data["is_stale"] is True

    # Toggle availability (supervisor updates responder profile)
    avail_resp = client.patch(
        f"/api/v1/responders/{resp_id}/availability",
        headers=sup_headers,
        json={"is_available": True},
    )
    assert avail_resp.status_code == 200
    assert avail_resp.json()["is_available"] is True

    # Location update with gps_consent=True
    fresh_ts = datetime.now(timezone.utc).isoformat()
    loc_ok = client.post(
        f"/api/v1/responders/{resp_id}/location",
        headers=sup_headers,
        json={
            "lat": 12.9718,
            "lon": 77.5949,
            "gps_consent": True,
            "location_updated_at": fresh_ts,
        },
    )
    assert loc_ok.status_code == 200
    assert loc_ok.json()["lat"] == pytest.approx(12.9718)
    assert loc_ok.json()["lon"] == pytest.approx(77.5949)
    assert loc_ok.json()["is_stale"] is False

    # Stale timestamp (> 120s ago) -> is_stale=True
    stale_ts = (datetime.now(timezone.utc) - timedelta(seconds=180)).isoformat()
    loc_stale = client.post(
        f"/api/v1/responders/{resp_id}/location",
        headers=sup_headers,
        json={
            "lat": 12.9718,
            "lon": 77.5949,
            "gps_consent": True,
            "location_updated_at": stale_ts,
        },
    )
    assert loc_stale.status_code == 200
    assert loc_stale.json()["is_stale"] is True

    # Withdraw consent -> coordinates cleared
    loc_revoked = client.post(
        f"/api/v1/responders/{resp_id}/location",
        headers=sup_headers,
        json={
            "lat": 12.9718,
            "lon": 77.5949,
            "gps_consent": False,
        },
    )
    assert loc_revoked.status_code == 200
    assert loc_revoked.json()["gps_consent"] is False
    assert loc_revoked.json()["lat"] is None
    assert loc_revoked.json()["lon"] is None
    assert loc_revoked.json()["location_updated_at"] is None


def test_websocket_dashboard_receives_live_telemetry_and_capacity_alert(
    client: TestClient,
) -> None:
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    sec_headers = _login_as(client, "security", "dev-security-pass")

    z_resp = client.post(
        "/api/v1/zones",
        headers=admin_headers,
        json={
            "code": "ws-zone",
            "name": "WebSocket Zone",
            "zone_type": "entry",
            "capacity": 100,
            "area_m2": 50.0,
        },
    )
    zone_id = z_resp.json()["id"]

    admin_token = admin_headers["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(f"/ws/dashboard?token={admin_token}") as ws:
        ingest_resp = client.post(
            "/api/v1/telemetry/counts",
            headers=sec_headers,
            json={
                "zone_id": zone_id,
                "camera_id": "cam-ws-1",
                "ts": "2026-11-30T11:00:00Z",
                "person_count": 85,
                "uncertainty_low": 80.0,
                "uncertainty_high": 90.0,
                "density_p_m2": 1.7,
                "is_simulated": True,
            },
        )
        assert ingest_resp.status_code == 202

        msg_count = ws.receive_json()
        assert msg_count["event"] == "zone.count_updated"
        assert msg_count["data"]["zone_id"] == zone_id
        assert msg_count["data"]["person_count"] == 85
        assert msg_count["data"]["alert_level"] == "warning"

        msg_alert = ws.receive_json()
        assert msg_alert["event"] == "capacity.alert"
        assert msg_alert["data"]["zone_id"] == zone_id
        assert msg_alert["data"]["alert_level"] == "warning"

    # Analytics summary reflects live counts
    summary_resp = client.get("/api/v1/analytics/summary", headers=sec_headers)
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["kpis"]["total_people"] == 85
    assert summary["kpis"]["total_capacity"] == 100
    assert len(summary["count_history"]) == 1

    # CORS headers present for localhost:5173
    cors_resp = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors_resp.status_code == 200
    assert cors_resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
