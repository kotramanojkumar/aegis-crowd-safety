"""Stage 7 & 9 hybrid edge-to-cloud synchronization and offline recovery tests."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from backend.database import get_repository
from backend.main import app
from backend.routes.sync import get_sync_store
from edge.sync.outbox import CloudSyncWorker, PersistentEdgeOutbox


def _login(client: TestClient, username: str = "admin", password: str = "dev-admin-pass") -> str:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()["access_token"]


def test_outbox_bounded_and_rejects_raw_media(tmp_path: Path) -> None:
    outbox = PersistentEdgeOutbox(tmp_path / "outbox.db", edge_id="edge-test-01", max_queue_size=3)

    with pytest.raises(ValueError, match="forbidden"):
        outbox.enqueue(event_type="telemetry.count", payload={"frame_data": "abc"})

    for idx in range(5):
        outbox.enqueue(event_type="telemetry.count", payload={"person_count": idx})

    # Bounded to 3 items, keeping the newest 3 sequences (3, 4, 5)
    assert outbox.pending_count() == 3
    due = outbox.peek_due(limit=10)
    assert [e.seq for e in due] == [3, 4, 5]

    # Survives restart
    restarted = PersistentEdgeOutbox(tmp_path / "outbox.db", edge_id="edge-test-01", max_queue_size=3)
    assert restarted.pending_count() == 3


def test_hybrid_offline_outage_sync_dedup_and_conflict_handling(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("AEGIS_DEPLOYMENT_MODE", "hybrid")
    repo = get_repository()
    repo.clear()
    get_sync_store().clear()

    seeded = repo.seed_ghat_scenario()
    zone = seeded["zones"][0]
    cam = seeded["cameras"][0]

    client = TestClient(app)
    token = _login(client, "admin", "dev-admin-pass")

    outbox = PersistentEdgeOutbox(tmp_path / "hybrid_outbox.db", edge_id="edge-ghat-01")
    t0 = datetime.now(timezone.utc)

    # 1. Enqueue offline telemetry + incident while internet is disconnected
    outbox.enqueue(
        event_type="telemetry.count",
        event_ts=t0,
        payload={
            "zone_id": zone.id,
            "camera_id": cam.id,
            "ts": t0.isoformat(),
            "person_count": 77,
            "uncertainty_low": 73.0,
            "uncertainty_high": 81.0,
            "density_p_m2": 0.92,
            "correction_source": "tripwire_flow",
            "is_simulated": True,
        },
    )
    outbox.enqueue(
        event_type="incident.upsert",
        event_ts=t0 + timedelta(seconds=1),
        payload={
            "incident_id": "inc-offline-001",
            "zone_id": zone.id,
            "severity": "high",
            "title": "Offline Surge Alert",
            "lat": 12.97,
            "lon": 77.59,
            "is_simulated": True,
        },
    )

    # 2. Failed transport -> exponential backoff & SYNC_FAILED state
    def failing_transport(url: str, body: dict, headers: dict):
        raise ConnectionError("Internet unreachable")

    worker_offline = CloudSyncWorker(
        outbox,
        cloud_base_url="http://testserver",
        bearer_token=token,
        transport=failing_transport,
    )
    st_fail = worker_offline.flush_once(now=t0)
    assert st_fail.state == "SYNC_FAILED"
    assert st_fail.pending_count == 2
    assert "Internet unreachable" in (st_fail.last_error or "")

    # 3. Restore connectivity -> flush through FastAPI TestClient
    def testclient_transport(url: str, body: dict, headers: dict):
        path = url.split("http://testserver", 1)[1]
        r = client.post(path, json=body, headers=headers)
        return r.status_code, r.json()

    worker_online = CloudSyncWorker(
        outbox,
        cloud_base_url="http://testserver",
        bearer_token=token,
        transport=testclient_transport,
    )
    st_ok = worker_online.flush_once(now=t0 + timedelta(seconds=30))
    assert st_ok.state == "CONNECTED"
    assert st_ok.pending_count == 0
    assert st_ok.last_sync_at is not None

    # Verify telemetry & single incident persisted
    assert repo.get_zone(zone.id).current_count == 77
    assert len(repo.list_incidents()) == 1

    # 4. Replay exact same incident event -> idempotent, zero duplicate incident
    replay_res = client.post(
        "/api/v1/sync/events",
        json={
            "edge_id": "edge-ghat-01",
            "events": [
                {
                    "event_id": "replay-dup-inc",
                    "edge_id": "edge-ghat-01",
                    "seq": 99,
                    "event_type": "incident.upsert",
                    "event_ts": (t0 + timedelta(seconds=2)).isoformat(),
                    "payload": {
                        "incident_id": "inc-offline-001",
                        "zone_id": zone.id,
                        "severity": "high",
                        "title": "Offline Surge Alert",
                        "lat": 12.97,
                        "lon": 77.59,
                        "is_simulated": True,
                    },
                }
            ],
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert replay_res.status_code == 202
    assert len(repo.list_incidents()) == 1

    # 5. Stale offline telemetry must NOT overwrite newer zone count
    stale_res = client.post(
        "/api/v1/sync/events",
        json={
            "edge_id": "edge-ghat-01",
            "events": [
                {
                    "event_id": "stale-telemetry-1",
                    "edge_id": "edge-ghat-01",
                    "seq": 100,
                    "event_type": "telemetry.count",
                    "event_ts": (t0 - timedelta(minutes=10)).isoformat(),
                    "payload": {
                        "zone_id": zone.id,
                        "camera_id": cam.id,
                        "ts": (t0 - timedelta(minutes=10)).isoformat(),
                        "person_count": 5,
                        "uncertainty_low": 4.0,
                        "uncertainty_high": 6.0,
                        "density_p_m2": 0.05,
                        "correction_source": "tripwire_flow",
                        "is_simulated": True,
                    },
                }
            ],
        },
        headers={"Authorization": f"Bearer {token}"},
    )
    assert stale_res.status_code == 202
    assert "stale-telemetry-1" in stale_res.json()["stale_ignored_event_ids"]
    assert repo.get_zone(zone.id).current_count == 77

    # 6. Verify /api/v1/sync/status
    status_res = client.get("/api/v1/sync/status", headers={"Authorization": f"Bearer {token}"})
    assert status_res.status_code == 200
    assert status_res.json()["deployment_mode"] == "hybrid"
    assert status_res.json()["total_acked_events"] >= 3
