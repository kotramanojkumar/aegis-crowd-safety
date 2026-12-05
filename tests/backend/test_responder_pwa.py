"""Phase 3.4 tests: Responder Mobile PWA authentication, scoping, playbook checklist, push & offline sync."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def pwa_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_p34.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-phase34-key-32bytes!")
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
    from backend.app.models import AdminAccount
    from backend.app.security import create_token, hash_password

    app = create_app()
    with TestClient(app) as tc:
        setup_res = tc.post("/api/v1/auth/setup", json={"username": "admin_p34", "password": "strong-password-123"})
        admin_token = setup_res.json()["access_token"]

        with db_mod.SessionLocal() as db:
            for uname in ("resp_alice", "resp_bob", "unlinked_user"):
                if not db.query(AdminAccount).filter(AdminAccount.username == uname).first():
                    db.add(AdminAccount(username=uname, password_hash=hash_password("RespPass123!"), role="responder"))
            db.commit()

        alice_token = create_token("resp_alice", "access", 600)
        bob_token = create_token("resp_bob", "access", 600)
        unlinked_token = create_token("unlinked_user", "access", 600)
        yield tc, admin_token, alice_token, bob_token, unlinked_token

    test_engine.dispose()
    get_settings.cache_clear()


def test_pwa_auth_scoping_actions_playbook_push_and_offline_sync(pwa_env):
    tc, admin_tok, alice_tok, bob_tok, unlinked_tok = pwa_env
    admin_h = {"Authorization": f"Bearer {admin_tok}"}
    alice_h = {"Authorization": f"Bearer {alice_tok}"}
    bob_h = {"Authorization": f"Bearer {bob_tok}"}
    unlinked_h = {"Authorization": f"Bearer {unlinked_tok}"}

    # Unlinked account cannot access PWA
    assert tc.get("/api/v1/pwa/me", headers=unlinked_h).status_code == 403

    # Register Alice & Bob responders linked to accounts
    r_alice = tc.post(
        "/api/v1/responders",
        headers=admin_h,
        json={"name": "Alice Field", "account_username": "resp_alice", "team": "security", "skills": ["crowd_control"]},
    ).json()
    r_bob = tc.post(
        "/api/v1/responders",
        headers=admin_h,
        json={"name": "Bob Field", "account_username": "resp_bob", "team": "medical", "skills": ["first_aid"]},
    ).json()

    # Create incident + playbook execution + dispatch Alice
    inc = tc.post(
        "/api/v1/incidents",
        headers=admin_h,
        json={"title": "Gate West Crowd Surge", "incident_type": "overcrowding", "severity": "critical", "zone_id": "zone-west"},
    ).json()
    exe = tc.post(f"/api/v1/incidents/{inc['id']}/playbook-executions", headers=admin_h, json={}).json()
    assign = tc.post(
        "/api/v1/dispatches",
        headers=admin_h,
        json={"incident_id": inc["id"], "responder_id": r_alice["id"], "responsibility": "Hold West Inflow", "playbook_execution_id": exe["id"]},
    ).json()

    # Alice sees her assignment; Bob sees 0 and gets 403 on Alice's assignment
    alice_me = tc.get("/api/v1/pwa/me", headers=alice_h)
    assert alice_me.status_code == 200
    assert alice_me.json()["active_assignment_count"] == 1
    assert tc.get("/api/v1/pwa/assignments", headers=bob_h).json()["items"] == []
    assert tc.get(f"/api/v1/pwa/assignments/{assign['id']}", headers=bob_h).status_code == 403
    assert tc.post(f"/api/v1/pwa/assignments/{assign['id']}/action", headers=bob_h, json={"action": "accepted"}).status_code == 403

    # Alice views detail + playbook checklist
    det = tc.get(f"/api/v1/pwa/assignments/{assign['id']}", headers=alice_h)
    assert det.status_code == 200
    assert det.json()["playbook_execution"] is not None
    v1 = det.json()["version"]

    # Reject without reason -> 422; invalid transition dispatched -> completed -> 422
    assert tc.post(f"/api/v1/pwa/assignments/{assign['id']}/action", headers=alice_h, json={"action": "rejected", "reason": "", "expected_version": v1}).status_code == 422
    assert tc.post(f"/api/v1/pwa/assignments/{assign['id']}/action", headers=alice_h, json={"action": "completed", "expected_version": v1}).status_code == 422

    # Accept -> En Route -> On Scene
    acc = tc.post(f"/api/v1/pwa/assignments/{assign['id']}/action", headers=alice_h, json={"action": "accepted", "expected_version": v1})
    assert acc.status_code == 200
    v2 = acc.json()["version"]

    # Offline sync with stale version -> conflict; valid version -> applied
    sync_res = tc.post(
        "/api/v1/pwa/sync",
        headers=alice_h,
        json={
            "items": [
                {"client_op_id": "op-stale", "kind": "assignment_action", "assignment_id": assign["id"], "payload": {"action": "en_route", "expected_version": v1}},
                {"client_op_id": "op-valid", "kind": "assignment_action", "assignment_id": assign["id"], "payload": {"action": "en_route", "expected_version": v2}},
                {"client_op_id": "op-avail", "kind": "availability", "payload": {"availability_status": "busy"}},
            ]
        },
    )
    assert sync_res.status_code == 200
    by_id = {r["client_op_id"]: r for r in sync_res.json()["results"]}
    assert by_id["op-stale"]["status"] == "conflict"
    assert by_id["op-valid"]["status"] == "applied"
    assert by_id["op-avail"]["status"] == "applied"

    # Playbook step execution by Alice (approval step blocked until supervisor approves)
    pb_actions = det.json()["playbook_execution"]["actions"]
    step1 = pb_actions[0]
    appr_step = next(a for a in pb_actions if a["requires_approval"])
    pb_ver = det.json()["playbook_execution"]["version"]

    s1 = tc.post(f"/api/v1/pwa/assignments/{assign['id']}/playbook-step", headers=alice_h, json={"action_id": step1["id"], "status": "in_progress", "expected_version": pb_ver})
    assert s1.status_code == 200
    pb_ver = s1.json()["execution_version"]
    s1c = tc.post(f"/api/v1/pwa/assignments/{assign['id']}/playbook-step", headers=alice_h, json={"action_id": step1["id"], "status": "completed", "expected_version": pb_ver})
    assert s1c.status_code == 200
    pb_ver = s1c.json()["execution_version"]

    # Approval step cannot be completed by responder without supervisor approval
    sa = tc.post(f"/api/v1/pwa/assignments/{assign['id']}/playbook-step", headers=alice_h, json={"action_id": appr_step["id"], "status": "in_progress", "expected_version": pb_ver})
    pb_ver = sa.json()["execution_version"]
    assert tc.post(f"/api/v1/pwa/assignments/{assign['id']}/playbook-step", headers=alice_h, json={"action_id": appr_step["id"], "status": "completed", "expected_version": pb_ver}).status_code == 422

    # Structured communication
    comm = tc.post(f"/api/v1/pwa/assignments/{assign['id']}/communicate", headers=alice_h, json={"comm_type": "request_assistance", "message": "Need 1 extra marshal at west turnstile"})
    assert comm.status_code == 201

    # Push subscription lifecycle
    sub = tc.post("/api/v1/pwa/push/subscribe", headers=alice_h, json={"endpoint": "https://push.example.com/sub/alice123", "p256dh": "key", "auth": "auth"})
    assert sub.status_code == 201
    assert tc.get("/api/v1/pwa/push/status", headers=alice_h).json()["active_subscriptions"] == 1
    assert tc.delete("/api/v1/pwa/push/subscribe?endpoint=https://push.example.com/sub/alice123", headers=alice_h).status_code == 200
    assert tc.get("/api/v1/pwa/push/status", headers=alice_h).json()["active_subscriptions"] == 0
