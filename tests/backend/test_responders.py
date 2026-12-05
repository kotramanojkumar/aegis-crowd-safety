"""Milestone 7 tests: Responder contacts, incident dispatch, and no-login token-gated response updates."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m7.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-7-key-32b")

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


def test_responder_dispatch_and_no_login_response(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    resp = tc.post(
        "/api/v1/responders",
        headers=headers,
        json={"name": "Asha Verma", "team": "medical", "phone": "+919999999999", "email": "asha@example.com"},
    )
    assert resp.status_code == 201
    resp_id = resp.json()["id"]

    inc = tc.post("/api/v1/incidents", headers=headers, json={"title": "Medical Assist", "severity": "critical"}).json()

    disp = tc.post(f"/api/v1/incidents/{inc['id']}/dispatch", headers=headers, json={"responder_id": resp_id})
    assert disp.status_code == 201
    link_token = disp.json()["dispatches"][0]["token"]

    # Public no-login responder view
    pub_get = tc.get(f"/api/v1/respond/{link_token}")
    assert pub_get.status_code == 200
    assert pub_get.json()["incident"]["code"] == inc["code"]

    # Responder accepts with ETA and then marks reached -> incident moves to in_progress
    acc = tc.post(f"/api/v1/respond/{link_token}", json={"action": "accept", "eta_minutes": 3, "note": "On my way"})
    assert acc.status_code == 200
    assert acc.json()["dispatch_status"] == "accepted"

    reached = tc.post(f"/api/v1/respond/{link_token}", json={"action": "reached", "lat": 28.61, "lng": 77.21})
    assert reached.status_code == 200
    assert reached.json()["dispatch_status"] == "reached"
    assert reached.json()["incident_status"] == "in_progress"

    # Invalid token rejected
    assert tc.get("/api/v1/respond/nonexistent-token").status_code == 404


def test_phase33_registry_teams_skills_availability_and_recommendations(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    # Default teams & skills seeded
    teams = tc.get("/api/v1/responders/teams", headers=headers)
    assert teams.status_code == 200
    assert len(teams.json()["items"]) >= 6

    skills = tc.get("/api/v1/responders/skills", headers=headers)
    assert skills.status_code == 200
    assert len(skills.json()["items"]) >= 6

    # Create medical & crowd_management responders
    r_med = tc.post(
        "/api/v1/responders",
        headers=headers,
        json={
            "name": "Dr. Meera",
            "role": "medic",
            "team": "medical",
            "skills": ["first_aid", "cpr"],
            "assigned_zones": ["zone-gate-1"],
        },
    ).json()
    r_sec = tc.post(
        "/api/v1/responders",
        headers=headers,
        json={
            "name": "Ravi Guard",
            "role": "responder",
            "team": "security",
            "skills": ["crowd_control"],
            "assigned_zones": ["zone-gate-2"],
        },
    ).json()
    r_off = tc.post(
        "/api/v1/responders",
        headers=headers,
        json={
            "name": "Off Duty Sam",
            "team": "medical",
            "skills": ["first_aid"],
            "availability_status": "off_duty",
        },
    ).json()

    # Manual zone check-in (privacy-preserving, no covert GPS)
    z_res = tc.post(
        f"/api/v1/responders/{r_med['id']}/zone",
        headers=headers,
        json={"zone_id": "zone-gate-1", "source": "manual_checkin", "confidence": "high"},
    )
    assert z_res.status_code == 200
    assert z_res.json()["current_zone_id"] == "zone-gate-1"
    assert z_res.json()["location_sharing_enabled"] is False

    # Create incident in zone-gate-1
    inc = tc.post(
        "/api/v1/incidents",
        headers=headers,
        json={"title": "Medical Assist Gate 1", "incident_type": "medical_assistance", "severity": "critical", "zone_id": "zone-gate-1"},
    ).json()

    # Recommendations exclude off_duty responder & rank Dr. Meera highest
    rec_res = tc.post(
        f"/api/v1/incidents/{inc['id']}/responder-recommendations",
        headers=headers,
        json={"required_skills": ["first_aid"], "required_role": "medic", "zone_id": "zone-gate-1"},
    )
    assert rec_res.status_code == 200
    recs = rec_res.json()["recommendations"]
    rec_ids = [r["responder"]["id"] for r in recs]
    assert r_off["id"] not in rec_ids
    assert recs[0]["responder"]["id"] == r_med["id"]
    assert recs[0]["suitability_score"] > recs[1]["suitability_score"]


def test_phase33_dispatch_lifecycle_concurrency_reassignment_notifications_and_isolation(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    r1 = tc.post(
        "/api/v1/responders",
        headers=headers,
        json={"name": "Lead Alpha", "team": "crowd_management", "skills": ["egress_marshal"], "email": "alpha@example.com"},
    ).json()
    r2 = tc.post(
        "/api/v1/responders",
        headers=headers,
        json={"name": "Lead Beta", "team": "crowd_management", "skills": ["egress_marshal"]},
    ).json()
    r_unavail = tc.post(
        "/api/v1/responders",
        headers=headers,
        json={"name": "Unavailable Max", "team": "security", "availability_status": "unavailable"},
    ).json()

    inc = tc.post(
        "/api/v1/incidents",
        headers=headers,
        json={"title": "Exit Bottleneck", "incident_type": "exit_congestion", "severity": "warning", "venue_id": "venue-x"},
    ).json()

    # Dispatch unavailable without override -> 422
    unavail_disp = tc.post(
        "/api/v1/dispatches",
        headers=headers,
        json={"incident_id": inc["id"], "responder_id": r_unavail["id"], "responsibility": "Gate Hold"},
    )
    assert unavail_disp.status_code == 422

    # Valid dispatch
    d1 = tc.post(
        "/api/v1/dispatches",
        headers=headers,
        json={"incident_id": inc["id"], "responder_id": r1["id"], "responsibility": "Clear Exit Gate"},
    )
    assert d1.status_code == 201
    a1 = d1.json()
    assert a1["status"] == "dispatched"
    assert len(a1["notifications"]) == 1

    # Duplicate active assignment -> 409
    dup = tc.post(
        "/api/v1/dispatches",
        headers=headers,
        json={"incident_id": inc["id"], "responder_id": r1["id"], "responsibility": "Clear Exit Gate"},
    )
    assert dup.status_code == 409

    # Invalid transition dispatched -> completed -> 422
    bad_tr = tc.post(
        f"/api/v1/dispatches/{a1['id']}/transition",
        headers=headers,
        json={"to_status": "completed", "expected_version": a1["version"]},
    )
    assert bad_tr.status_code == 422

    # Stale expected_version -> 409
    stale = tc.post(
        f"/api/v1/dispatches/{a1['id']}/transition",
        headers=headers,
        json={"to_status": "acknowledged", "expected_version": a1["version"] + 10},
    )
    assert stale.status_code == 409

    # Reject without reason -> 422
    no_reason = tc.post(
        f"/api/v1/dispatches/{a1['id']}/transition",
        headers=headers,
        json={"to_status": "rejected", "reason": "", "expected_version": a1["version"]},
    )
    assert no_reason.status_code == 422

    # Reject with reason, then reassign to r2
    rej = tc.post(
        f"/api/v1/dispatches/{a1['id']}/transition",
        headers=headers,
        json={"to_status": "rejected", "reason": "Handling adjacent gate", "expected_version": a1["version"]},
    )
    assert rej.status_code == 200
    reassigned = tc.post(
        f"/api/v1/dispatches/{a1['id']}/reassign",
        headers=headers,
        json={"new_responder_id": r2["id"], "reason": "Reassigned after rejection", "expected_version": rej.json()["version"]},
    )
    assert reassigned.status_code == 200
    a2 = reassigned.json()
    assert a2["responder_id"] == r2["id"]
    assert a2["status"] == "dispatched"

    # Complete lifecycle on a2: accepted -> on_scene -> completed
    acc = tc.post(f"/api/v1/dispatches/{a2['id']}/transition", headers=headers, json={"to_status": "accepted", "expected_version": a2["version"]})
    assert acc.status_code == 200
    on_sc = tc.post(f"/api/v1/dispatches/{a2['id']}/transition", headers=headers, json={"to_status": "on_scene", "expected_version": acc.json()["version"]})
    assert on_sc.status_code == 200
    assert on_sc.json()["arrived_at"] is not None
    comp = tc.post(f"/api/v1/dispatches/{a2['id']}/transition", headers=headers, json={"to_status": "completed", "expected_version": on_sc.json()["version"]})
    assert comp.status_code == 200

    # Retry notification safely
    retry = tc.post(f"/api/v1/dispatches/{a1['id']}/notifications/retry", headers=headers)
    assert retry.status_code == 200

    # Analytics
    an = tc.get("/api/v1/dispatches/analytics", headers=headers)
    assert an.status_code == 200
    assert an.json()["total_assignments"] >= 2
    assert an.json()["avg_time_to_arrival_sec"] is not None

    # Cross-venue isolation check
    from backend.app.routes_auth import get_current_admin

    class _VenueYAdmin:
        username = "venue_y_admin"
        role = "admin"
        venue_id = "venue-y"

    tc.app.dependency_overrides[get_current_admin] = lambda: _VenueYAdmin()
    try:
        cross = tc.post(
            f"/api/v1/dispatches/{a2['id']}/transition",
            headers=headers,
            json={"to_status": "cancelled"},
        )
        assert cross.status_code == 403
    finally:
        tc.app.dependency_overrides.pop(get_current_admin, None)
