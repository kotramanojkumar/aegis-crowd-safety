"""Stage 4.1 Phase 1: Multi-venue and cross-organization isolation regression tests."""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def iso_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s41_p1.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage41-key-32bytes")
    monkeypatch.setenv("CS_MEDIA_DIR", str(tmp_path / "media"))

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
        yield tc, db_mod.SessionLocal


def test_phase1_multi_venue_and_cross_org_isolation(iso_env):
    client, SessionLocal = iso_env
    from backend.app.models import (
        AdminAccount,
        AlertRule,
        Camera,
        CameraGroup,
        Incident,
        Organization,
        Responder,
        ResponsePlaybook,
        Venue,
        VenueMembership,
        Zone,
    )
    from backend.app.security import create_token, hash_password

    def _auth(username: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {create_token(username, 'access', 3600)}"}

    with SessionLocal() as db:
        org_a = Organization(id=str(uuid.uuid4()), name="Org A", code=f"org-a-{uuid.uuid4().hex[:6]}")
        org_b = Organization(id=str(uuid.uuid4()), name="Org B", code=f"org-b-{uuid.uuid4().hex[:6]}")
        db.add_all([org_a, org_b])
        db.flush()

        v_a1 = Venue(id=str(uuid.uuid4()), organization_id=org_a.id, name="A1", code=f"A1-{uuid.uuid4().hex[:4]}")
        v_a2 = Venue(id=str(uuid.uuid4()), organization_id=org_a.id, name="A2", code=f"A2-{uuid.uuid4().hex[:4]}")
        v_b1 = Venue(id=str(uuid.uuid4()), organization_id=org_b.id, name="B1", code=f"B1-{uuid.uuid4().hex[:4]}")
        db.add_all([v_a1, v_a2, v_b1])
        db.flush()

        g_a1 = CameraGroup(id=str(uuid.uuid4()), venue_id=v_a1.id, name="GA1", kind="floor")
        g_a2 = CameraGroup(id=str(uuid.uuid4()), venue_id=v_a2.id, name="GA2", kind="floor")
        g_b1 = CameraGroup(id=str(uuid.uuid4()), venue_id=v_b1.id, name="GB1", kind="floor")
        db.add_all([g_a1, g_a2, g_b1])
        db.flush()

        c_a1 = Camera(id=str(uuid.uuid4()), name="Cam A1", source_type="file", source_uri_enc="", group_id=g_a1.id)
        c_b1 = Camera(id=str(uuid.uuid4()), name="Cam B1", source_type="file", source_uri_enc="", group_id=g_b1.id)
        db.add_all([c_a1, c_b1])
        db.flush()

        z_a1 = Zone(id=str(uuid.uuid4()), camera_id=c_a1.id, name="Z A1", polygon_norm=[[0, 0], [1, 0], [1, 1], [0, 1]])
        z_b1 = Zone(id=str(uuid.uuid4()), camera_id=c_b1.id, name="Z B1", polygon_norm=[[0, 0], [1, 0], [1, 1], [0, 1]])
        db.add_all([z_a1, z_b1])
        db.flush()

        rule_a1 = AlertRule(id=str(uuid.uuid4()), rule_type="overcrowding", zone_id=z_a1.id)
        rule_b1 = AlertRule(id=str(uuid.uuid4()), rule_type="overcrowding", zone_id=z_b1.id)
        db.add_all([rule_a1, rule_b1])

        inc_a1 = Incident(id=str(uuid.uuid4()), code=f"INC-A1-{uuid.uuid4().hex[:4]}", title="Inc A1", incident_type="overcrowding", severity="high", venue_id=v_a1.id, camera_id=c_a1.id)
        inc_a2 = Incident(id=str(uuid.uuid4()), code=f"INC-A2-{uuid.uuid4().hex[:4]}", title="Inc A2", incident_type="overcrowding", severity="high", venue_id=v_a2.id)
        inc_b1 = Incident(id=str(uuid.uuid4()), code=f"INC-B1-{uuid.uuid4().hex[:4]}", title="Inc B1", incident_type="overcrowding", severity="high", venue_id=v_b1.id, camera_id=c_b1.id)
        db.add_all([inc_a1, inc_a2, inc_b1])

        pb_b1 = ResponsePlaybook(id=str(uuid.uuid4()), code=f"PB-B1-{uuid.uuid4().hex[:4]}", name="PB B1", incident_category="overcrowding", venue_id=v_b1.id, is_default_template=False)
        db.add(pb_b1)

        resp_b1 = Responder(id=str(uuid.uuid4()), name="Resp B1", role="Security", team="security", venue_id=v_b1.id)
        db.add(resp_b1)

        multi_user = AdminAccount(
            id=str(uuid.uuid4()),
            username=f"multi_{uuid.uuid4().hex[:5]}",
            password_hash=hash_password("Pass1234!"),
            role="venue_admin",
            organization_id=org_a.id,
            venue_id=None,
            is_active=True,
        )
        org_a_admin = AdminAccount(
            id=str(uuid.uuid4()),
            username=f"orga_{uuid.uuid4().hex[:5]}",
            password_hash=hash_password("Pass1234!"),
            role="org_admin",
            organization_id=org_a.id,
            venue_id=None,
            is_active=True,
        )
        db.add_all([multi_user, org_a_admin])
        db.flush()

        db.add_all([
            VenueMembership(user_id=multi_user.id, venue_id=v_a1.id, role_code="venue_admin", is_active=True),
            VenueMembership(user_id=multi_user.id, venue_id=v_a2.id, role_code="venue_admin", is_active=True),
        ])
        db.commit()

        h_multi = _auth(multi_user.username)
        h_orga = _auth(org_a_admin.username)

        ids = {
            "v_a1": v_a1.id, "v_a2": v_a2.id, "v_b1": v_b1.id,
            "c_a1": c_a1.id, "c_b1": c_b1.id,
            "rule_a1": rule_a1.id, "rule_b1": rule_b1.id,
            "inc_a1": inc_a1.id, "inc_a2": inc_a2.id, "inc_b1": inc_b1.id,
            "pb_b1": pb_b1.id, "resp_b1": resp_b1.id,
        }

    # 1. analytics_flow & analytics_overview
    r = client.get("/api/v1/analytics/flow", headers=h_multi)
    assert r.status_code == 200
    assert client.get(f"/api/v1/analytics/flow?venue_id={ids['v_b1']}", headers=h_multi).status_code == 403

    r = client.get("/api/v1/analytics/overview", headers=h_multi)
    assert r.status_code == 200
    assert r.json()["total_incidents"] == 2

    # 2. Incidents: multi_user and org_a_admin cannot access Org B incident even with venue_id=None
    assert client.get(f"/api/v1/incidents/{ids['inc_a1']}", headers=h_multi).status_code == 200
    assert client.get(f"/api/v1/incidents/{ids['inc_a2']}", headers=h_multi).status_code == 200
    assert client.get(f"/api/v1/incidents/{ids['inc_b1']}", headers=h_multi).status_code == 403
    assert client.get(f"/api/v1/incidents/{ids['inc_b1']}", headers=h_orga).status_code == 403
    inc_ids = [i["id"] for i in client.get("/api/v1/incidents", headers=h_multi).json()["items"]]
    assert ids["inc_a1"] in inc_ids and ids["inc_a2"] in inc_ids and ids["inc_b1"] not in inc_ids

    # 3. Playbooks: multi_user and org_a_admin blocked on v_b1 playbook
    assert client.get(f"/api/v1/playbooks/{ids['pb_b1']}", headers=h_multi).status_code == 403
    assert client.get(f"/api/v1/playbooks/{ids['pb_b1']}", headers=h_orga).status_code == 403
    pb_ids = [p["id"] for p in client.get("/api/v1/playbooks", headers=h_multi).json()["items"]]
    assert ids["pb_b1"] not in pb_ids

    # 4. Responders: multi_user and org_a_admin blocked on v_b1 responder
    assert client.patch(f"/api/v1/responders/{ids['resp_b1']}", json={"role": "Lead"}, headers=h_multi).status_code == 403
    assert client.patch(f"/api/v1/responders/{ids['resp_b1']}", json={"role": "Lead"}, headers=h_orga).status_code == 403
    resp_ids = [x["id"] for x in client.get("/api/v1/responders", headers=h_multi).json()["items"]]
    assert ids["resp_b1"] not in resp_ids

    # 5. list_rules scoped to authorized venues
    rule_ids = [x["id"] for x in client.get("/api/v1/rules", headers=h_multi).json()["items"]]
    assert ids["rule_a1"] in rule_ids and ids["rule_b1"] not in rule_ids

    # 6. create_group requires explicit venue_id for multi-venue user and blocks unauthorized venue_id
    assert client.post("/api/v1/groups", json={"name": "Ambiguous"}, headers=h_multi).status_code == 400
    assert client.post("/api/v1/groups", json={"name": "Cross", "venue_id": ids["v_b1"]}, headers=h_multi).status_code == 403
    r_grp = client.post("/api/v1/groups", json={"name": "Valid A2", "venue_id": ids["v_a2"]}, headers=h_multi)
    assert r_grp.status_code == 201
    assert r_grp.json()["venue_id"] == ids["v_a2"]

    # 7. system_health scopes cameras and workers
    r_h = client.get("/api/v1/health", headers=h_multi)
    assert r_h.status_code == 200
    assert r_h.json()["cameras"]["total"] == 1
    assert all(w["camera_id"] != ids["c_b1"] for w in r_h.json()["workers"])
