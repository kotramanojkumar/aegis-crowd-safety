"""Phase 3.2 tests: Intelligent Emergency Response Playbook Engine."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def pb_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_p32.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-phase32-key-32bytes!")
    monkeypatch.setenv("CS_MEDIA_DIR", str(tmp_path / "media"))

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from backend.app import db as db_mod
    from backend.app.config import get_settings

    get_settings.cache_clear()
    test_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as tc:
        res = tc.post("/api/v1/auth/setup", json={"username": "admin_p32", "password": "strong-password-123"})
        yield tc, res.json()["access_token"]

    test_engine.dispose()
    get_settings.cache_clear()


def test_default_10_templates_seeded_and_crud_versioning(pb_client):
    client, token = pb_client
    headers = {"Authorization": f"Bearer {token}"}

    res = client.get("/api/v1/playbooks", headers=headers)
    assert res.status_code == 200
    items = res.json()["items"]
    assert len(items) >= 10
    codes = {p["code"] for p in items}
    assert "PB-HIGH-DENSITY" in codes
    assert "PB-CRITICAL-MULTI-ZONE" in codes

    # Create custom venue playbook
    create_res = client.post(
        "/api/v1/playbooks",
        headers=headers,
        json={
            "code": "PB-CUSTOM-GATE",
            "name": "Gate North Custom Protocol",
            "description": "Custom venue procedure",
            "incident_category": "overcrowding",
            "severity": "critical",
            "venue_id": "venue-north",
            "escalation_minutes": 4,
            "reminder_minutes": 2,
            "steps": [
                {"title": "Check north sensors", "instruction": "Verify count", "responsible_role": "operator", "requires_approval": False},
                {"title": "Open bypass gate", "instruction": "Needs supervisor", "responsible_role": "supervisor", "requires_approval": True},
            ],
        },
    )
    assert create_res.status_code == 201
    pb = create_res.json()
    assert pb["active_version"] == 1
    assert len(pb["steps"]) == 2

    # Update creates version 2
    upd = client.put(
        f"/api/v1/playbooks/{pb['id']}",
        headers=headers,
        json={
            "name": "Gate North Custom Protocol v2",
            "notes": "Added medical standby",
            "steps": [
                {"title": "Check north sensors", "instruction": "Verify count", "responsible_role": "operator", "requires_approval": False},
                {"title": "Open bypass gate", "instruction": "Needs supervisor", "responsible_role": "supervisor", "requires_approval": True},
                {"title": "Stage medical standby", "instruction": "Standby near exit", "responsible_role": "medical", "requires_approval": False},
            ],
        },
    )
    assert upd.status_code == 200
    assert upd.json()["active_version"] == 2
    assert len(upd.json()["versions"]) == 2

    # Deactivate & Activate
    deact = client.post(f"/api/v1/playbooks/{pb['id']}/deactivate", headers=headers)
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False

    act = client.post(f"/api/v1/playbooks/{pb['id']}/activate", headers=headers)
    assert act.status_code == 200
    assert act.json()["is_active"] is True


def test_playbook_execution_approvals_skip_block_concurrency_and_analytics(pb_client):
    client, token = pb_client
    headers = {"Authorization": f"Bearer {token}"}

    # Create incident
    inc_res = client.post(
        "/api/v1/incidents",
        headers=headers,
        json={
            "title": "Concourse Overcrowding",
            "incident_type": "overcrowding",
            "severity": "critical",
            "zone_id": "zone-concourse-1",
        },
    )
    assert inc_res.status_code == 201
    inc_id = inc_res.json()["id"]

    # Recommend playbook
    rec = client.get(f"/api/v1/incidents/{inc_id}/recommended-playbook", headers=headers)
    assert rec.status_code == 200
    assert rec.json()["recommended"]["code"] == "PB-HIGH-DENSITY"

    # Start execution
    start = client.post(f"/api/v1/incidents/{inc_id}/playbook-executions", headers=headers, json={})
    assert start.status_code == 201
    exe = start.json()
    exe_id = exe["id"]
    assert exe["status"] == "active"
    assert len(exe["actions"]) == 4

    # Duplicate active execution -> 409
    dup_start = client.post(f"/api/v1/incidents/{inc_id}/playbook-executions", headers=headers, json={})
    assert dup_start.status_code == 409

    step1 = exe["actions"][0]
    step2 = exe["actions"][1]
    step3 = exe["actions"][2]  # requires_approval=True
    step4 = exe["actions"][3]

    # Invalid transition pending -> completed -> 422
    bad_tr = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step1['id']}",
        headers=headers,
        json={"status": "completed", "expected_version": exe["version"]},
    )
    assert bad_tr.status_code == 422

    # Skipping without reason -> 422
    no_reason = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step2['id']}",
        headers=headers,
        json={"status": "skipped", "reason": "", "expected_version": exe["version"]},
    )
    assert no_reason.status_code == 422

    # Stale expected_version -> 409
    stale = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step1['id']}",
        headers=headers,
        json={"status": "in_progress", "expected_version": exe["version"] + 50},
    )
    assert stale.status_code == 409

    # Complete step 1
    r1 = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step1['id']}",
        headers=headers,
        json={"status": "in_progress", "expected_version": exe["version"]},
    )
    assert r1.status_code == 200
    v = r1.json()["version"]
    r1b = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step1['id']}",
        headers=headers,
        json={"status": "completed", "expected_version": v},
    )
    assert r1b.status_code == 200
    v = r1b.json()["version"]

    # Skip step 2 with reason
    r2 = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step2['id']}",
        headers=headers,
        json={"status": "skipped", "reason": "Marshals already stationed at gate", "expected_version": v},
    )
    assert r2.status_code == 200
    v = r2.json()["version"]

    # Step 3 requires supervisor approval before completion
    r3_start = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step3['id']}",
        headers=headers,
        json={"status": "in_progress", "expected_version": v},
    )
    v = r3_start.json()["version"]
    unapproved = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step3['id']}",
        headers=headers,
        json={"status": "completed", "expected_version": v},
    )
    assert unapproved.status_code == 422

    # Approve step 3
    appr = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step3['id']}/approve",
        headers=headers,
        json={"decision": "approved", "comment": "Overflow lane cleared", "expected_version": v},
    )
    assert appr.status_code == 200
    v = appr.json()["version"]
    r3_done = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step3['id']}",
        headers=headers,
        json={"status": "completed", "expected_version": v},
    )
    assert r3_done.status_code == 200
    v = r3_done.json()["version"]

    # Block then complete step 4? No, skip step 4 after blocking to finish execution
    r4_blk = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step4['id']}",
        headers=headers,
        json={"status": "blocked", "reason": "PA amplifier rebooting", "expected_version": v},
    )
    assert r4_blk.status_code == 200
    v = r4_blk.json()["version"]
    r4_skip = client.post(
        f"/api/v1/playbook-executions/{exe_id}/actions/{step4['id']}",
        headers=headers,
        json={"status": "skipped", "reason": "Used handheld megaphones instead", "expected_version": v},
    )
    assert r4_skip.status_code == 200
    assert r4_skip.json()["status"] == "completed"
    assert r4_skip.json()["progress_pct"] == 100.0

    # Analytics
    an = client.get("/api/v1/playbooks/analytics", headers=headers)
    assert an.status_code == 200
    data = an.json()
    assert data["total_executions"] >= 1
    assert data["completed_executions"] >= 1
    assert data["skipped_actions"] >= 2


def test_playbook_escalation_dedup_authorization_and_venue_isolation(pb_client):
    client, token = pb_client
    headers = {"Authorization": f"Bearer {token}"}

    from backend.app.db import SessionLocal
    from backend.app.models import AdminAccount, PlaybookExecution
    from backend.app.security import create_token, hash_password

    with SessionLocal() as db:
        for uname, role in [("resp_p32", "responder"), ("op_p32", "operator")]:
            if not db.query(AdminAccount).filter(AdminAccount.username == uname).first():
                db.add(AdminAccount(username=uname, password_hash=hash_password("TestPass123!"), role=role))
        db.commit()

    resp_headers = {"Authorization": f"Bearer {create_token('resp_p32', 'access', 600)}"}
    op_headers = {"Authorization": f"Bearer {create_token('op_p32', 'access', 600)}"}

    # Responder cannot create playbook -> 403
    r_pb = client.post(
        "/api/v1/playbooks",
        headers=resp_headers,
        json={
            "name": "Unauthorized PB",
            "incident_category": "overcrowding",
            "steps": [{"title": "Step 1", "responsible_role": "operator"}],
        },
    )
    assert r_pb.status_code == 403

    # Create incident & start execution
    inc = client.post(
        "/api/v1/incidents",
        headers=headers,
        json={"title": "Escalation Test", "incident_type": "exit_congestion", "severity": "critical"},
    ).json()
    exe = client.post(f"/api/v1/incidents/{inc['id']}/playbook-executions", headers=headers, json={}).json()

    # Responder cannot approve -> 403
    appr_step = next(a for a in exe["actions"] if a["requires_approval"])
    op_appr = client.post(
        f"/api/v1/playbook-executions/{exe['id']}/actions/{appr_step['id']}/approve",
        headers=resp_headers,
        json={"decision": "approved"},
    )
    assert op_appr.status_code == 403

    # Time-based escalation check without duplicate notifications
    with SessionLocal() as db:
        row = db.query(PlaybookExecution).filter(PlaybookExecution.id == exe["id"]).first()
        row.initiated_at = datetime.now(timezone.utc) - timedelta(minutes=15)
        db.commit()

    chk1 = client.post("/api/v1/playbook-executions/check-escalations", headers=headers)
    assert chk1.status_code == 200
    assert chk1.json()["notifications_sent"] == 1
    assert exe["id"] in chk1.json()["escalated_ids"]

    # Second check does NOT send duplicate notification
    chk2 = client.post("/api/v1/playbook-executions/check-escalations", headers=headers)
    assert chk2.status_code == 200
    assert chk2.json()["notifications_sent"] == 0

    # Venue isolation check using venue-scoped admin attribute on get_current_admin
    pb_a = client.post(
        "/api/v1/playbooks",
        headers=headers,
        json={
            "code": "PB-VENUE-A",
            "name": "Venue A Only",
            "incident_category": "overcrowding",
            "venue_id": "venue-a",
            "steps": [{"title": "Step A", "responsible_role": "operator"}],
        },
    )
    assert pb_a.status_code == 201
    pb_a_id = pb_a.json()["id"]

    # Simulate venue-b scoped user via AdminAccount monkeypatch/override
    from backend.app.main import app as fastapi_app
    from backend.app.routes_auth import get_current_admin

    class _VenueBAdmin:
        username = "venue_b_admin"
        role = "admin"
        venue_id = "venue-b"

    # Access app from client
    client.app.dependency_overrides[get_current_admin] = lambda: _VenueBAdmin()
    try:
        cross_get = client.get(f"/api/v1/playbooks/{pb_a_id}", headers=headers)
        assert cross_get.status_code == 403
        cross_upd = client.put(f"/api/v1/playbooks/{pb_a_id}", headers=headers, json={"name": "Hijack"})
        assert cross_upd.status_code == 403
    finally:
        client.app.dependency_overrides.pop(get_current_admin, None)
