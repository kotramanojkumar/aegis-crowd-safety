"""Phase 6 integration tests: security headers, rate limiting, E2E latency, and 9-camera load."""

from __future__ import annotations

import math
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.database import get_repository
from backend.main import _USER_STORE, app
from backend.middleware import SlidingWindowRateLimiter
from backend.pairing import get_pairing_store
from backend.telemetry_ingest import get_telemetry_buffer
from backend.ws import get_ws_manager

_FRAME_EXTENSIONS = frozenset({".jpg", ".jpeg", ".png", ".bmp", ".webp", ".mp4", ".avi", ".raw"})
_REPO_ROOT = Path(__file__).resolve().parents[2]
_IGNORED_DIRS = frozenset({".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"})


@pytest.fixture(autouse=True)
def _reset_state() -> None:
    get_repository().clear()
    get_telemetry_buffer().clear()
    get_pairing_store().clear()
    get_ws_manager().clear()
    _USER_STORE.clear()
    app.dependency_overrides.clear()
    SlidingWindowRateLimiter.reset()
    yield
    get_repository().clear()
    get_telemetry_buffer().clear()
    get_pairing_store().clear()
    get_ws_manager().clear()
    _USER_STORE.clear()
    app.dependency_overrides.clear()
    SlidingWindowRateLimiter.reset()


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


def _list_frame_files(root: Path) -> set[Path]:
    found: set[Path] = set()
    for path in root.rglob("*"):
        if any(part in _IGNORED_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix.lower() in _FRAME_EXTENSIONS:
            found.add(path)
    return found


def test_security_headers_on_health_and_api_v1(client: TestClient) -> None:
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    assert health_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert health_resp.headers.get("X-Frame-Options") == "DENY"
    assert health_resp.headers.get("Referrer-Policy") == "no-referrer"
    assert health_resp.headers.get("Cache-Control") != "no-store"

    # Unauthenticated /api/v1/* response (401)
    unauth_resp = client.get("/api/v1/zones")
    assert unauth_resp.status_code == 401
    assert unauth_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert unauth_resp.headers.get("X-Frame-Options") == "DENY"
    assert unauth_resp.headers.get("Referrer-Policy") == "no-referrer"
    assert unauth_resp.headers.get("Cache-Control") == "no-store"

    # Authenticated /api/v1/* response (200)
    headers = _login_as(client, "admin", "dev-admin-pass")
    zones_resp = client.get("/api/v1/zones", headers=headers)
    assert zones_resp.status_code == 200
    assert zones_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert zones_resp.headers.get("X-Frame-Options") == "DENY"
    assert zones_resp.headers.get("Referrer-Policy") == "no-referrer"
    assert zones_resp.headers.get("Cache-Control") == "no-store"


def test_login_rate_limiter_returns_429_retry_after_and_preserves_cors(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    origin = "http://localhost:5173"

    # Default threshold is 20 requests / 60s
    for _ in range(20):
        resp = client.post(
            "/api/v1/auth/login",
            headers={"Origin": origin},
            json={"username": "admin", "password": "wrong-password"},
        )
        assert resp.status_code == 401

    throttled = client.post(
        "/api/v1/auth/login",
        headers={"Origin": origin},
        json={"username": "admin", "password": "dev-admin-pass"},
    )
    assert throttled.status_code == 429
    retry_after = throttled.headers.get("Retry-After")
    assert retry_after is not None
    assert int(retry_after) >= 1
    assert throttled.headers.get("Access-Control-Allow-Origin") == origin
    assert throttled.headers.get("Cache-Control") == "no-store"
    assert throttled.headers.get("X-Content-Type-Options") == "nosniff"

    # reset() clears the bucket cleanly
    SlidingWindowRateLimiter.reset()
    recovered = client.post(
        "/api/v1/auth/login",
        headers={"Origin": origin},
        json={"username": "admin", "password": "dev-admin-pass"},
    )
    assert recovered.status_code == 200

    # Env override allows disabling or tuning rate limit
    monkeypatch.setenv("AEGIS_RATE_LIMIT_ENABLED", "false")
    for _ in range(25):
        bypassed = client.post(
            "/api/v1/auth/login",
            json={"username": "admin", "password": "wrong-password"},
        )
        assert bypassed.status_code == 401


def test_end_to_end_telemetry_to_websocket_latency_p50_p95(client: TestClient) -> None:
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    sec_headers = _login_as(client, "security", "dev-security-pass")

    zone_resp = client.post(
        "/api/v1/zones",
        headers=admin_headers,
        json={
            "code": "latency-zone",
            "name": "Latency Test Zone",
            "zone_type": "entry",
            "capacity": 1000,
            "area_m2": 500.0,
        },
    )
    assert zone_resp.status_code == 201
    zone_id = zone_resp.json()["id"]

    latencies_ms: list[float] = []
    sample_count = 25

    sec_token = sec_headers["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(f"/ws/dashboard?token={sec_token}") as ws:
        for idx in range(sample_count):
            payload = {
                "zone_id": zone_id,
                "camera_id": "cam-latency-01",
                "ts": datetime.now(timezone.utc).isoformat(),
                "person_count": 10 + idx,
                "uncertainty_low": float(8 + idx),
                "uncertainty_high": float(12 + idx),
                "density_p_m2": (10 + idx) / 500.0,
                "is_simulated": True,
            }
            t0 = time.perf_counter()
            post_resp = client.post(
                "/api/v1/telemetry/counts",
                headers=sec_headers,
                json=payload,
            )
            assert post_resp.status_code == 202
            ws_msg = ws.receive_json()
            t1 = time.perf_counter()

            assert ws_msg["event"] == "zone.count_updated"
            assert ws_msg["data"]["zone_id"] == zone_id
            assert ws_msg["data"]["person_count"] == 10 + idx
            latencies_ms.append((t1 - t0) * 1000.0)

    sorted_latencies = sorted(latencies_ms)
    p50_ms = statistics.median(sorted_latencies)
    p95_index = max(0, math.ceil(0.95 * len(sorted_latencies)) - 1)
    p95_ms = sorted_latencies[p95_index]

    print(
        f"E2E telemetry->WS latency (n={sample_count}): "
        f"p50_ms={p50_ms:.3f}, p95_ms={p95_ms:.3f}"
    )
    assert p95_ms <= 5000.0


def test_concurrent_9_camera_simulated_telemetry_load_and_zero_frame_files(
    client: TestClient,
) -> None:
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    sec_headers = _login_as(client, "security", "dev-security-pass")

    zone_ids: list[str] = []
    camera_ids: list[str] = []
    for z_idx in range(9):
        z_resp = client.post(
            "/api/v1/zones",
            headers=admin_headers,
            json={
                "code": f"sim-zone-{z_idx + 1}",
                "name": f"Sim Zone {z_idx + 1}",
                "zone_type": "water_edge",
                "capacity": 500,
                "area_m2": 250.0,
            },
        )
        assert z_resp.status_code == 201, z_resp.text
        zone_id = z_resp.json()["id"]
        zone_ids.append(zone_id)

        cam_resp = client.post(
            "/api/v1/cameras",
            headers=admin_headers,
            json={
                "zone_id": zone_id,
                "code": f"cam-sim-{z_idx + 1:02d}",
                "name": f"Sim Camera {z_idx + 1}",
                "lat": 23.182 + z_idx * 0.001,
                "lon": 75.768 + z_idx * 0.001,
                "source_type": "SIMULATED",
                "source_uri": f"sim://camera-{z_idx + 1:02d}",
                "is_simulated": True,
            },
        )
        assert cam_resp.status_code == 201, cam_resp.text
        camera_ids.append(cam_resp.json()["id"])

    before_frames = _list_frame_files(_REPO_ROOT)

    def _send_camera_burst(cam_idx: int) -> list[int]:
        zone_id = zone_ids[cam_idx]
        camera_id = camera_ids[cam_idx]
        statuses: list[int] = []
        for burst_idx in range(5):
            resp = client.post(
                "/api/v1/telemetry/counts",
                headers=sec_headers,
                json={
                    "zone_id": zone_id,
                    "camera_id": camera_id,
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "person_count": 20 + cam_idx * 5 + burst_idx,
                    "uncertainty_low": 18.0,
                    "uncertainty_high": 70.0,
                    "density_p_m2": 0.25,
                    "is_simulated": True,
                },
            )
            statuses.append(resp.status_code)
        return statuses

    with ThreadPoolExecutor(max_workers=9) as pool:
        results = list(pool.map(_send_camera_burst, range(9)))

    assert len(results) == 9
    for cam_statuses in results:
        assert cam_statuses == [202, 202, 202, 202, 202]

    latest_resp = client.get("/api/v1/telemetry/latest", headers=sec_headers)
    assert latest_resp.status_code == 200
    assert latest_resp.json()["count"] == 9

    after_frames = _list_frame_files(_REPO_ROOT)
    assert after_frames == before_frames


def test_websocket_requires_auth_and_responder_idor_blocked(client: TestClient) -> None:
    from starlette.websockets import WebSocketDisconnect

    # 1. Unauthenticated WebSocket connection must be rejected (SEC-001)
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect("/ws/dashboard"):
            pass
    assert exc_info.value.code == 1008

    # 2. Volunteer cannot modify another responder's availability or GPS (SEC-002)
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    vol_headers = _login_as(client, "volunteer", "dev-volunteer-pass")
    created = client.post(
        "/api/v1/responders",
        headers=admin_headers,
        json={
            "username": "med-idor-test",
            "full_name": "Medical Responder",
            "role": "medical",
            "gps_consent": False,
        },
    )
    assert created.status_code == 201
    resp_id = created.json()["id"]

    avail_resp = client.patch(
        f"/api/v1/responders/{resp_id}/availability",
        headers=vol_headers,
        json={"is_available": True},
    )
    assert avail_resp.status_code == 403

    loc_resp = client.post(
        f"/api/v1/responders/{resp_id}/location",
        headers=vol_headers,
        json={"gps_consent": True, "lat": 12.97, "lon": 77.59},
    )
    assert loc_resp.status_code == 403
