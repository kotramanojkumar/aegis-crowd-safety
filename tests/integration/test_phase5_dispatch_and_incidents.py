"""Integration tests for Phase 5 Incident Escalation, Deduplication, Dispatch, and Notifications."""

from __future__ import annotations

import io
import json
import urllib.error
from datetime import datetime, timedelta, timezone
from typing import Any

import pytest
from fastapi.testclient import TestClient

from backend.contracts import IncidentStatus, Role, ZoneType
from backend.database import IncidentRecord, ResponderRecord, get_repository
from backend.dispatch.osrm_router import CongestionAwareDispatcher, OSRMClient
from backend.incidents.dedup_and_escalation import EscalationEngine, IncidentDeduplicator
from backend.main import _USER_STORE, app
from backend.notifications.dispatcher import (
    NotificationDispatcher,
    NotificationTarget,
    build_telegram_callback_data,
)
from backend.routes.dispatch import _ESCALATION_ENGINE, _NOTIFICATION_STATES
from backend.ws import get_ws_manager


@pytest.fixture(autouse=True)
def _reset_state() -> None:
    get_repository().clear()
    get_ws_manager().clear()
    _USER_STORE.clear()
    _NOTIFICATION_STATES.clear()
    _ESCALATION_ENGINE._emitted_levels.clear()
    app.dependency_overrides.clear()
    yield
    get_repository().clear()
    get_ws_manager().clear()
    _USER_STORE.clear()
    _NOTIFICATION_STATES.clear()
    _ESCALATION_ENGINE._emitted_levels.clear()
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
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_incident_deduplication_merges_and_preserves_audit_history() -> None:
    repo = get_repository()
    zone = repo.create_zone(
        code="DEDUP-Z1",
        name="Dedup Zone",
        zone_type=ZoneType.entry,
        capacity=100,
        area_m2=80.0,
    )
    now = datetime.now(timezone.utc)
    primary = IncidentRecord(
        id="inc-primary",
        zone_id=zone.id,
        status=IncidentStatus.Created,
        severity="high",
        title="Crowd Bottleneck at Gate A",
        lat=12.97150,
        lon=77.59450,
        created_at=now,
        updated_at=now,
    )
    duplicate = IncidentRecord(
        id="inc-dup-1",
        zone_id=zone.id,
        status=IncidentStatus.Created,
        severity="critical",
        title="Crowd Bottleneck at Gate A",
        lat=12.97160,
        lon=77.59455,
        created_at=now + timedelta(seconds=45),
        updated_at=now + timedelta(seconds=45),
    )
    far_incident = IncidentRecord(
        id="inc-far",
        zone_id=zone.id,
        status=IncidentStatus.Created,
        severity="medium",
        title="Crowd Bottleneck at Gate A",
        lat=12.98000,
        lon=77.60500,
        created_at=now + timedelta(seconds=20),
        updated_at=now + timedelta(seconds=20),
    )

    dedup = IncidentDeduplicator(max_distance_m=50.0, window_seconds=300.0)
    res_dup = dedup.deduplicate(duplicate, [primary], repo=repo, actor_id="u1", actor_role="admin")
    assert res_dup.is_duplicate is True
    assert res_dup.primary_incident_id == "inc-primary"
    assert res_dup.merged_incident_id == "inc-dup-1"
    assert res_dup.merged_count == 2
    assert len(res_dup.audit_trail) == 1
    assert len(dedup.get_merge_history("inc-primary")) == 1

    logs = repo.list_audit_logs()
    assert any(log.action == "incident.deduplicated" and log.resource_id == "inc-primary" for log in logs)

    res_far = dedup.deduplicate(far_incident, [primary])
    assert res_far.is_duplicate is False
    assert res_far.primary_incident_id == "inc-far"


def test_escalation_engine_progression_and_ack_skip() -> None:
    t0 = datetime(2026, 11, 30, 10, 0, 0, tzinfo=timezone.utc)
    inc = IncidentRecord(
        id="inc-esc-1",
        zone_id="zone-1",
        status=IncidentStatus.Notified,
        severity="critical",
        title="Unacknowledged Medical Emergency",
        created_at=t0,
        updated_at=t0,
    )
    engine = EscalationEngine(
        next_candidate_after_sec=60.0,
        supervisor_after_sec=180.0,
        control_room_after_sec=300.0,
    )

    assert engine.evaluate_incident(inc, now=t0 + timedelta(seconds=30)) is None

    act1 = engine.evaluate_incident(inc, now=t0 + timedelta(seconds=75))
    assert act1 is not None
    assert act1.level == "next_candidate"

    # Same tier should not re-emit
    assert engine.evaluate_incident(inc, now=t0 + timedelta(seconds=90)) is None

    act2 = engine.evaluate_incident(inc, now=t0 + timedelta(seconds=200))
    assert act2 is not None
    assert act2.level == "supervisor"

    act3 = engine.evaluate_incident(inc, now=t0 + timedelta(seconds=350))
    assert act3 is not None
    assert act3.level == "control_room"

    acked = inc.model_copy(
        update={"status": IncidentStatus.Acknowledged, "acknowledged_at": t0 + timedelta(seconds=360)}
    )
    assert engine.evaluate_incident(acked, now=t0 + timedelta(seconds=400)) is None


def test_dispatcher_rejects_stale_gps_and_withdrawn_consent() -> None:
    now = datetime.now(timezone.utc)
    inc = IncidentRecord(
        id="inc-filter-1",
        zone_id="z1",
        status=IncidentStatus.Created,
        severity="high",
        title="Medical Assist",
        lat=12.9715,
        lon=77.5945,
        created_at=now,
        updated_at=now,
    )
    responders = [
        ResponderRecord(
            id="r-unavail",
            username="r_unavail",
            full_name="Unavailable",
            role=Role.medical,
            gps_consent=True,
            lat=12.9715,
            lon=77.5945,
            location_updated_at=now,
            is_available=False,
            created_at=now,
            updated_at=now,
        ),
        ResponderRecord(
            id="r-noconsent",
            username="r_noconsent",
            full_name="No Consent",
            role=Role.medical,
            gps_consent=False,
            lat=None,
            lon=None,
            location_updated_at=None,
            is_available=True,
            created_at=now,
            updated_at=now,
        ),
        ResponderRecord(
            id="r-stale",
            username="r_stale",
            full_name="Stale GPS",
            role=Role.medical,
            gps_consent=True,
            lat=12.9715,
            lon=77.5945,
            location_updated_at=now - timedelta(seconds=600),
            is_available=True,
            created_at=now,
            updated_at=now,
        ),
        ResponderRecord(
            id="r-valid",
            username="r_valid",
            full_name="Valid Fresh",
            role=Role.medical,
            gps_consent=True,
            lat=12.9720,
            lon=77.5950,
            location_updated_at=now - timedelta(seconds=10),
            is_available=True,
            created_at=now,
            updated_at=now,
        ),
    ]

    dispatcher = CongestionAwareDispatcher()
    plan = dispatcher.rank_candidates(
        incident=inc,
        responders=responders,
        zone_density_p_m2=2.0,
        now=now,
        stale_threshold_sec=120,
    )

    assert [c.responder_id for c in plan.candidates] == ["r-valid"]
    reasons = {r.responder_id: r.reason for r in plan.rejected}
    assert reasons == {
        "r-unavail": "not_available",
        "r-noconsent": "gps_consent_withdrawn",
        "r-stale": "stale_gps",
    }


def test_congestion_aware_vs_nearest_by_distance_ranking() -> None:
    now = datetime.now(timezone.utc)
    inc = IncidentRecord(
        id="inc-rank-1",
        zone_id="z1",
        status=IncidentStatus.Created,
        severity="critical",
        title="Medical Emergency Collapse",
        lat=12.9715,
        lon=77.5945,
        created_at=now,
        updated_at=now,
    )
    # Near volunteer with existing workload and slightly older GPS vs slightly farther free medical responder
    r_near_busy = ResponderRecord(
        id="r-near-busy",
        username="near_vol",
        full_name="Near Busy Volunteer",
        role=Role.volunteer,
        gps_consent=True,
        lat=12.9716,
        lon=77.5946,
        location_updated_at=now - timedelta(seconds=100),
        is_available=True,
        assigned_incident_id="other-inc",
        created_at=now,
        updated_at=now,
    )
    r_far_med = ResponderRecord(
        id="r-far-med",
        username="fresh_med",
        full_name="Fresh Medical",
        role=Role.medical,
        gps_consent=True,
        lat=12.9720,
        lon=77.5950,
        location_updated_at=now - timedelta(seconds=2),
        is_available=True,
        assigned_incident_id=None,
        created_at=now,
        updated_at=now,
    )

    dispatcher = CongestionAwareDispatcher()
    nearest_plan = dispatcher.rank_candidates(
        incident=inc,
        responders=[r_near_busy, r_far_med],
        zone_density_p_m2=3.0,
        strategy="nearest_by_distance",
        now=now,
        stale_threshold_sec=120,
    )
    assert nearest_plan.candidates[0].responder_id == "r-near-busy"

    congestion_plan = dispatcher.rank_candidates(
        incident=inc,
        responders=[r_near_busy, r_far_med],
        zone_density_p_m2=3.0,
        strategy="congestion_aware",
        now=now,
        stale_threshold_sec=120,
    )
    assert congestion_plan.candidates[0].responder_id == "r-far-med"
    assert congestion_plan.candidates[0].eta_adjusted_sec > congestion_plan.candidates[0].eta_base_sec


def test_osrm_live_vs_haversine_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime.now(timezone.utc)
    inc = IncidentRecord(
        id="inc-osrm-1",
        zone_id="z1",
        status=IncidentStatus.Created,
        severity="high",
        title="Gate Congestion",
        lat=12.9715,
        lon=77.5945,
        created_at=now,
        updated_at=now,
    )
    resp = ResponderRecord(
        id="r1",
        username="sec1",
        full_name="Security 1",
        role=Role.security,
        gps_consent=True,
        lat=12.9725,
        lon=77.5955,
        location_updated_at=now,
        is_available=True,
        created_at=now,
        updated_at=now,
    )

    class _FakeHTTPResp(io.BytesIO):
        status = 200

        def __enter__(self) -> _FakeHTTPResp:
            return self

        def __exit__(self, *args: object) -> None:
            self.close()

    def _mock_urlopen_ok(req: Any, timeout: float = 1.5) -> _FakeHTTPResp:
        assert "/table/v1/foot/" in req.full_url
        assert "destinations=0" in req.full_url
        body = json.dumps({"code": "Ok", "durations": [[142.5]], "distances": [[210.0]]}).encode("utf-8")
        return _FakeHTTPResp(body)

    monkeypatch.setattr("urllib.request.urlopen", _mock_urlopen_ok)
    live_dispatcher = CongestionAwareDispatcher(
        osrm_client=OSRMClient(base_url="http://osrm.local:5000")
    )
    live_plan = live_dispatcher.rank_candidates(incident=inc, responders=[resp], now=now)
    assert live_plan.route_source == "osrm_live"
    assert live_plan.candidates[0].route_source == "osrm_live"
    assert live_plan.candidates[0].eta_base_sec == 142.5
    assert live_plan.candidates[0].distance_m == 210.0

    def _mock_urlopen_fail(req: Any, timeout: float = 1.5) -> Any:
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr("urllib.request.urlopen", _mock_urlopen_fail)
    fallback_plan = live_dispatcher.rank_candidates(incident=inc, responders=[resp], now=now)
    assert fallback_plan.route_source == "haversine_fallback"
    assert fallback_plan.candidates[0].route_source == "haversine_fallback"


def test_notification_dispatcher_honest_unconfigured_and_failed_states(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    notifier = NotificationDispatcher(
        vapid_private_key="",
        vapid_claims_sub="",
        telegram_bot_token="",
    )
    results = notifier.notify_responder(
        target=NotificationTarget(responder_id="r1"),
        incident_id="inc-1",
        title="Test Alert",
        severity="high",
        zone_id="z1",
    )
    assert len(results) == 2
    assert all(r.delivery_status == "unconfigured" for r in results)

    # Callback data must never exceed 64 bytes even for long IDs
    cb = build_telegram_callback_data("acknowledge", "incident-" + "x" * 60, "responder-" + "y" * 60)
    assert len(cb.encode("utf-8")) <= 64

    # Configured Telegram token + chat_id but network fails -> honestly "failed"
    def _mock_tg_fail(req: Any, timeout: float = 5.0) -> Any:
        raise urllib.error.URLError("network unreachable")

    monkeypatch.setattr("urllib.request.urlopen", _mock_tg_fail)
    tg_notifier = NotificationDispatcher(telegram_bot_token="123456:TESTTOKEN")
    tg_res = tg_notifier.send_telegram(
        responder_id="r1",
        chat_id="99999",
        incident_id="inc-1",
        text="Drill alert",
    )
    assert tg_res.channel == "telegram"
    assert tg_res.delivery_status == "failed"


def test_dispatch_routes_rbac_sim_scenario_notify_ws_and_escalate(client: TestClient) -> None:
    admin_headers = _login_as(client, "admin", "dev-admin-pass")
    volunteer_headers = _login_as(client, "volunteer", "dev-volunteer-pass")
    security_headers = _login_as(client, "security", "dev-security-pass")

    # RBAC: unauthenticated -> 401, volunteer/security -> 403
    assert client.post("/api/v1/dispatch/sim-scenario").status_code == 401
    assert client.post("/api/v1/dispatch/sim-scenario", headers=volunteer_headers).status_code == 403
    assert client.post("/api/v1/dispatch/sim-scenario", headers=security_headers).status_code == 403

    # Seed simulated Gate 5 scenario as admin
    seed_resp = client.post("/api/v1/dispatch/sim-scenario", headers=admin_headers)
    assert seed_resp.status_code == 201, seed_resp.text
    seed_data = seed_resp.json()
    assert seed_data["is_simulated"] is True
    assert seed_data["zone"]["is_simulated"] is True
    assert len(seed_data["responders"]) == 3
    incident_id = seed_data["incident"]["id"]

    # Candidates ranking
    cand_resp = client.post(
        f"/api/v1/dispatch/incidents/{incident_id}/candidates",
        headers=admin_headers,
        json={"strategy": "congestion_aware"},
    )
    assert cand_resp.status_code == 200, cand_resp.text
    plan = cand_resp.json()
    assert len(plan["candidates"]) == 2
    assert len(plan["rejected"]) == 1
    assert plan["rejected"][0]["reason"] == "stale_gps"

    # Notify transitions Created -> Notified and broadcasts incident.state_changed over /ws/dashboard
    admin_token = admin_headers["Authorization"].split(" ", 1)[1]
    with client.websocket_connect(f"/ws/dashboard?token={admin_token}") as ws:
        notify_resp = client.post(
            f"/api/v1/dispatch/incidents/{incident_id}/notify",
            headers=admin_headers,
            json={"strategy": "congestion_aware"},
        )
        assert notify_resp.status_code == 200, notify_resp.text
        notify_data = notify_resp.json()
        assert notify_data["incident"]["status"] == "Notified"
        assert all(
            r["delivery_status"] == "unconfigured"
            for r in notify_data["notification_state"]["results"]
        )
        ws_msg = ws.receive_json()
        assert ws_msg["event"] == "incident.state_changed"
        assert ws_msg["data"]["incident_id"] == incident_id
        assert ws_msg["data"]["status"] == "Notified"

    # Escalate after simulated elapsed time
    esc_resp = client.post(
        f"/api/v1/dispatch/incidents/{incident_id}/escalate",
        headers=admin_headers,
        json={"simulated_elapsed_seconds": 190.0},
    )
    assert esc_resp.status_code == 200, esc_resp.text
    esc_data = esc_resp.json()
    assert esc_data["escalated"] is True
    assert esc_data["action"]["level"] == "supervisor"

    audit_actions = [log.action for log in get_repository().list_audit_logs(limit=20)]
    assert "dispatch.sim_scenario_seeded" in audit_actions
    assert "incident.notified" in audit_actions
    assert "incident.escalated" in audit_actions
