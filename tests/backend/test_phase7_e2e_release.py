"""Phase 7: End-to-End Integration, Scenario Simulation, and 8-Role UAT Validation."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def e2e_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_p7_e2e.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-phase7-key-32bytes!")
    monkeypatch.setenv("CS_ENCRYPTION_KEY", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA=")
    monkeypatch.setenv("CS_MEDIA_DIR", str(tmp_path / "media"))

    from cryptography.fernet import Fernet
    monkeypatch.setenv("CS_ENCRYPTION_KEY", Fernet.generate_key().decode())

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.app import db as db_mod
    from backend.app.config import get_settings

    get_settings.cache_clear()
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = eng
    db_mod.SessionLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as tc:
        res = tc.post("/api/v1/auth/setup", json={"username": "super_p7", "password": "strong-password-123"})
        yield tc, res.json()["access_token"], db_mod.SessionLocal

    eng.dispose()
    get_settings.cache_clear()


def test_phase7_complete_end_to_end_workflow(e2e_env):
    tc, super_tok, SessionLocal = e2e_env
    h = {"Authorization": f"Bearer {super_tok}"}

    # 1. Organization & Venue
    org = tc.post("/api/v1/organizations", headers=h, json={"code": "P7-ORG", "name": "Phase 7 Org"}).json()
    venue = tc.post(
        "/api/v1/venues",
        headers=h,
        json={"organization_id": org["id"], "name": "Central Concourse", "capacity": 1000},
    ).json()
    assert tc.post(f"/api/v1/venues/{venue['id']}/switch", headers=h).status_code == 200

    # 2. Camera & Calibrated Zone
    cam = tc.post(
        "/api/v1/cameras",
        headers=h,
        json={"name": "Demo Concourse Cam", "source_type": "file", "source_uri": "samples/demo_crowd.mp4"},
    ).json()
    zone = tc.post(
        "/api/v1/zones",
        headers=h,
        json={
            "camera_id": cam["id"],
            "name": "Concourse Gate A",
            "zone_type": "normal",
            "polygon_norm": [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
            "area_sqm": 30.0,
            "max_occupancy": 60,
            "density_limit": 2.5,
            "dwell_limit_sec": 60,
            "is_calibrated": True,
        },
    ).json()

    # 3. AI Models & Intelligence endpoints
    assert tc.get("/api/v1/ai/models", headers=h).status_code == 200
    assert tc.get("/api/v1/ai/zones/intelligence", headers=h).status_code == 200

    # 4. Qualifying Alert -> Auto-Incident Creation
    from backend.app.models import AdminAccount, Alert
    from backend.app.routes_incidents import create_or_correlate_incident_from_alert
    from backend.app.security import create_token, hash_password

    with SessionLocal() as db:
        alert = Alert(
            camera_id=cam["id"],
            zone_id=zone["id"],
            alert_type="overcrowding",
            severity="critical",
            status="open",
            explanation="Simulated Phase 7 overcrowding scenario",
            measured_value=3.2,
            threshold_value=2.5,
        )
        db.add(alert)
        db.flush()
        inc, created = create_or_correlate_incident_from_alert(
            db, alert, actor="vision", atzri_score=86.0, contributing_factors=["density_high"], signal_confidence=0.92, signal_freshness="live"
        )
        inc.venue_id = venue["id"]
        db.add(AdminAccount(username="pwa_resp_p7", password_hash=hash_password("RespPass123!"), role="responder", venue_id=venue["id"]))
        db.commit()
        inc_id = inc.id
        assert created is True

    # 5. Playbook Recommendation & Initiation
    rec_pb = tc.get(f"/api/v1/incidents/{inc_id}/recommended-playbook", headers=h).json()
    assert rec_pb["recommended"]["code"] == "PB-HIGH-DENSITY"
    exe = tc.post(f"/api/v1/incidents/{inc_id}/playbook-executions", headers=h, json={}).json()

    # 6. Responder Registration, Recommendation & Dispatch
    resp = tc.post(
        "/api/v1/responders",
        headers=h,
        json={
            "name": "Marshal Priya",
            "account_username": "pwa_resp_p7",
            "team": "crowd_management",
            "skills": ["egress_marshal"],
            "venue_id": venue["id"],
            "assigned_zones": [zone["id"]],
        },
    ).json()
    recs = tc.post(
        f"/api/v1/incidents/{inc_id}/responder-recommendations",
        headers=h,
        json={"required_skills": ["egress_marshal"], "zone_id": zone["id"]},
    ).json()["recommendations"]
    assert recs[0]["responder"]["id"] == resp["id"]

    disp = tc.post(
        "/api/v1/dispatches",
        headers=h,
        json={
            "incident_id": inc_id,
            "responder_id": resp["id"],
            "responsibility": "Open overflow lane",
            "playbook_execution_id": exe["id"],
        },
    ).json()

    # 7. Responder Mobile PWA Execution
    pwa_h = {"Authorization": f"Bearer {create_token('pwa_resp_p7', 'access', 600)}"}
    a1 = tc.post(f"/api/v1/pwa/assignments/{disp['id']}/action", headers=pwa_h, json={"action": "accepted", "expected_version": disp["version"]}).json()
    a2 = tc.post(f"/api/v1/pwa/assignments/{disp['id']}/action", headers=pwa_h, json={"action": "on_scene", "expected_version": a1["version"]}).json()
    a3 = tc.post(f"/api/v1/pwa/assignments/{disp['id']}/action", headers=pwa_h, json={"action": "completed", "expected_version": a2["version"]}).json()
    assert a3["status"] == "completed"

    # 8. Incident Acknowledgement, Resolution & Analytics / Audit Verification
    inc_detail = tc.get(f"/api/v1/incidents/{inc_id}", headers=h).json()
    ack_res = tc.post(
        f"/api/v1/incidents/{inc_id}/acknowledge",
        headers=h,
        json={"note": "Acknowledged for resolution", "expected_version": inc_detail["version"]},
    )
    assert ack_res.status_code == 200
    res = tc.post(
        f"/api/v1/incidents/{inc_id}/resolve",
        headers=h,
        json={"resolution_summary": "Overflow lane opened and crowd density normalized", "expected_version": ack_res.json()["version"]},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "resolved"

    assert tc.get(f"/api/v1/incidents/stats?venue_id={venue['id']}", headers=h).json()["total"] >= 1
    assert tc.get(f"/api/v1/dispatches/analytics?venue_id={venue['id']}", headers=h).json()["completion_rate_pct"] == 100.0
    assert len(tc.get("/api/v1/audit/events", headers=h).json()["items"]) >= 3


def test_phase7_eight_role_uat_matrix(e2e_env):
    tc, _, SessionLocal = e2e_env
    from backend.app.models import AdminAccount
    from backend.app.security import create_token, hash_password

    roles = [
        "super_admin",
        "org_admin",
        "venue_admin",
        "ops_manager",
        "security_supervisor",
        "technical_operator",
        "medical_responder",
        "responder",
    ]
    with SessionLocal() as db:
        for r in roles:
            db.add(AdminAccount(username=f"uat_{r}", password_hash=hash_password("UatPass123!"), role=r))
        db.commit()

    # Check key RBAC boundaries across all 8 roles
    for r in roles:
        rh = {"Authorization": f"Bearer {create_token(f'uat_{r}', 'access', 600)}"}
        org_create = tc.post("/api/v1/organizations", headers=rh, json={"code": f"O-{r}", "name": f"Org {r}"})
        if r == "super_admin":
            assert org_create.status_code == 201
        else:
            assert org_create.status_code == 403

        inc_read = tc.get("/api/v1/incidents", headers=rh)
        assert inc_read.status_code == 200
