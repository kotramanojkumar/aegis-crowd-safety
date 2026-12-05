"""Phase 3.5 tests: RBAC, Multi-Organization, Multi-Venue Isolation, Invitations, Config Inheritance & Audit."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def rbac_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_p35.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-phase35-key-32bytes!")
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
        res = tc.post("/api/v1/auth/setup", json={"username": "superadmin", "password": "strong-password-123"})
        yield tc, res.json()["access_token"], db_mod.SessionLocal

    test_engine.dispose()
    get_settings.cache_clear()


def test_org_multi_venue_config_inheritance_and_cross_tenant_isolation(rbac_env):
    tc, super_tok, SessionLocal = rbac_env
    super_h = {"Authorization": f"Bearer {super_tok}"}

    # Create two organizations
    org_a = tc.post(
        "/api/v1/organizations",
        headers=super_h,
        json={"code": "ORG-A", "name": "Metro Events Org", "settings": {"default_density_limit": 4.0, "escalation_minutes": 4}},
    )
    assert org_a.status_code == 201
    org_a_id = org_a.json()["id"]

    org_b = tc.post(
        "/api/v1/organizations",
        headers=super_h,
        json={"code": "ORG-B", "name": "Harbor Arena Org"},
    )
    assert org_b.status_code == 201
    org_b_id = org_b.json()["id"]

    # Create multiple venues under Org A and one under Org B
    v_a1 = tc.post(
        "/api/v1/venues",
        headers=super_h,
        json={"organization_id": org_a_id, "name": "Metro Hall 1", "capacity": 1200, "settings": {"escalation_minutes": 3}},
    ).json()
    v_a2 = tc.post(
        "/api/v1/venues",
        headers=super_h,
        json={"organization_id": org_a_id, "name": "Metro Hall 2", "capacity": 800},
    ).json()
    v_b1 = tc.post(
        "/api/v1/venues",
        headers=super_h,
        json={"organization_id": org_b_id, "name": "Harbor Dome", "capacity": 2000},
    ).json()

    # Configuration inheritance: platform -> org -> venue
    eff = tc.get(f"/api/v1/config/effective?venue_id={v_a1['id']}", headers=super_h).json()
    assert eff["default_density_limit"] == 4.0  # inherited from Org A
    assert eff["escalation_minutes"] == 3       # overridden by Venue A1
    assert len(eff["source_chain"]) == 3

    # Invite a Venue Admin scoped ONLY to Venue A1
    inv = tc.post(
        "/api/v1/users/invite",
        headers=super_h,
        json={"email": "va1@metro.local", "full_name": "Venue A1 Admin", "role_code": "venue_admin", "organization_id": org_a_id, "venue_id": v_a1["id"]},
    )
    assert inv.status_code == 201
    inv_token = inv.json()["token"]

    acc = tc.post(
        "/api/v1/users/invitations/accept",
        json={"token": inv_token, "username": "va1_admin", "password": "VenuePass123!"},
    )
    assert acc.status_code == 200
    va1_login = tc.post("/api/v1/auth/login", json={"username": "va1_admin", "password": "VenuePass123!"})
    assert va1_login.status_code == 200
    va1_h = {"Authorization": f"Bearer {va1_login.json()['access_token']}"}

    # Venue A1 Admin can access Venue A1 and switch to it
    assert tc.get(f"/api/v1/venues/{v_a1['id']}/overview", headers=va1_h).status_code == 200
    assert tc.post(f"/api/v1/venues/{v_a1['id']}/switch", headers=va1_h).status_code == 200

    # NEGATIVE SECURITY TESTS: Venue A1 Admin CANNOT access Venue A2, Venue B1, Org B, or create Orgs
    assert tc.get(f"/api/v1/venues/{v_a2['id']}/overview", headers=va1_h).status_code == 403
    assert tc.get(f"/api/v1/venues/{v_b1['id']}/overview", headers=va1_h).status_code == 403
    assert tc.post(f"/api/v1/venues/{v_b1['id']}/switch", headers=va1_h).status_code == 403
    assert tc.get(f"/api/v1/venues?organization_id={org_b_id}", headers=va1_h).status_code == 403
    assert tc.get(f"/api/v1/incidents?venue_id={v_b1['id']}", headers=va1_h).status_code == 403
    assert tc.get(f"/api/v1/config/effective?venue_id={v_b1['id']}", headers=va1_h).status_code == 403
    assert tc.post("/api/v1/organizations", headers=va1_h, json={"code": "ILLEGAL", "name": "Illegal Org"}).status_code == 403


def test_rbac_permissions_invitation_expiry_and_audit_integrity(rbac_env):
    tc, super_tok, SessionLocal = rbac_env
    super_h = {"Authorization": f"Bearer {super_tok}"}

    from backend.app.models import AdminAccount, UserInvitation
    from backend.app.security import create_token, hash_password

    # Verify default roles & permissions seeded
    roles = tc.get("/api/v1/rbac/roles", headers=super_h).json()["items"]
    assert any(r["code"] == "security_supervisor" for r in roles)
    assert any(r["code"] == "medical_responder" for r in roles)

    # Create responder user & verify unauthorized API calls return 403
    with SessionLocal() as db:
        u = AdminAccount(username="resp_p35", password_hash=hash_password("RespPass123!"), role="responder", is_active=True)
        db.add(u)
        db.commit()
    resp_h = {"Authorization": f"Bearer {create_token('resp_p35', 'access', 600)}"}

    assert tc.post("/api/v1/organizations", headers=resp_h, json={"code": "R-ORG", "name": "Nope"}).status_code == 403
    assert tc.post("/api/v1/venues", headers=resp_h, json={"name": "Nope Venue"}).status_code == 403
    assert tc.post("/api/v1/users/invite", headers=resp_h, json={"email": "x@y.com"}).status_code == 403
    assert tc.get("/api/v1/audit/events", headers=resp_h).status_code == 403

    # Expired invitation is rejected with 401
    exp_inv = tc.post(
        "/api/v1/users/invite",
        headers=super_h,
        json={"email": "expired@metro.local", "role_code": "operator"},
    ).json()
    with SessionLocal() as db:
        row = db.query(UserInvitation).filter(UserInvitation.id == exp_inv["invitation_id"]).first()
        row.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()
    assert tc.post(
        "/api/v1/users/invitations/accept",
        json={"token": exp_inv["token"], "username": "late_user", "password": "LateUser123!"},
    ).status_code == 401

    # Audit log contains recorded administrative actions
    aud = tc.get("/api/v1/audit/events", headers=super_h)
    assert aud.status_code == 200
    assert any(e["action"] == "user.invited" for e in aud.json()["items"])
