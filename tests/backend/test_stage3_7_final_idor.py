"""Stage 3.7 final resource-level IDOR regression tests (tripwires, workers, groups, mobile revoke)."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def idor_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s37.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage37-key-32bytes")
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
        setup = tc.post("/api/v1/auth/setup", json={"username": "super", "password": "strong-password-123"}).json()
        h_super = {"Authorization": f"Bearer {setup['access_token']}"}

        org_a = tc.post("/api/v1/organizations", headers=h_super, json={"name": "Org A", "code": "ORGA"}).json()
        org_b = tc.post("/api/v1/organizations", headers=h_super, json={"name": "Org B", "code": "ORGB"}).json()
        va1 = tc.post("/api/v1/venues", headers=h_super, json={"organization_id": org_a["id"], "name": "VA1", "venue_type": "mall"}).json()
        vb1 = tc.post("/api/v1/venues", headers=h_super, json={"organization_id": org_b["id"], "name": "VB1", "venue_type": "stadium"}).json()

        from backend.app.models import AdminAccount, Camera, CameraGroup, Tripwire
        from backend.app.security import create_token, hash_password

        with db_mod.SessionLocal() as db:
            ga1 = CameraGroup(venue_id=va1["id"], name="Floor A1", kind="floor", sort_order=0)
            ga2 = CameraGroup(venue_id=va1["id"], name="Floor A2", kind="floor", sort_order=1)
            gb1 = CameraGroup(venue_id=vb1["id"], name="Floor B1", kind="floor", sort_order=0)
            db.add_all([ga1, ga2, gb1])
            db.flush()

            ca = Camera(group_id=ga1.id, name="Cam A", source_type="file", source_uri_enc="")
            cb = Camera(group_id=gb1.id, name="Cam B", source_type="file", source_uri_enc="")
            mob_a = Camera(group_id=ga1.id, name="Mob A", source_type="mobile", source_uri_enc="")
            mob_b = Camera(group_id=gb1.id, name="Mob B", source_type="mobile", source_uri_enc="")
            db.add_all([ca, cb, mob_a, mob_b])
            db.flush()

            tw_a = Tripwire(camera_id=ca.id, name="Line A", line_norm=[[0.1, 0.5], [0.9, 0.5]])
            tw_b = Tripwire(camera_id=cb.id, name="Line B", line_norm=[[0.1, 0.5], [0.9, 0.5]])
            db.add_all([tw_a, tw_b])

            u_va = AdminAccount(username="va_admin", password_hash=hash_password("strong-password-123"), role="venue_admin", organization_id=org_a["id"], venue_id=va1["id"], is_active=True)
            u_resp = AdminAccount(username="va_resp", password_hash=hash_password("strong-password-123"), role="responder", organization_id=org_a["id"], venue_id=va1["id"], is_active=True)
            db.add_all([u_va, u_resp])
            db.commit()

            ctx = {
                "va_tok": create_token("va_admin", "access", 900),
                "resp_tok": create_token("va_resp", "access", 900),
                "ga1_id": ga1.id,
                "ga2_id": ga2.id,
                "gb1_id": gb1.id,
                "ca_id": ca.id,
                "cb_id": cb.id,
                "mob_a_id": mob_a.id,
                "mob_b_id": mob_b.id,
                "tw_a_id": tw_a.id,
                "tw_b_id": tw_b.id,
            }
        yield tc, db_mod, ctx

    test_engine.dispose()
    get_settings.cache_clear()


def test_1_to_3_tripwire_update_and_delete_authorization(idor_env):
    tc, _, ctx = idor_env
    h_va = {"Authorization": f"Bearer {ctx['va_tok']}"}

    # 1. Authorized tripwire update -> 200
    ok_res = tc.patch(f"/api/v1/tripwires/{ctx['tw_a_id']}", headers=h_va, json={"name": "Line A Edited"})
    assert ok_res.status_code == 200
    assert ok_res.json()["name"] == "Line A Edited"

    # 2. Unauthorized cross-venue tripwire update -> 403
    assert tc.patch(f"/api/v1/tripwires/{ctx['tw_b_id']}", headers=h_va, json={"name": "Hijacked"}).status_code == 403

    # 3. Unauthorized tripwire deletion -> 403; authorized -> 204
    assert tc.delete(f"/api/v1/tripwires/{ctx['tw_b_id']}", headers=h_va).status_code == 403
    assert tc.delete(f"/api/v1/tripwires/{ctx['tw_a_id']}", headers=h_va).status_code == 204


def test_4_and_5_worker_restart_authorization(idor_env):
    tc, _, ctx = idor_env
    h_va = {"Authorization": f"Bearer {ctx['va_tok']}"}
    h_resp = {"Authorization": f"Bearer {ctx['resp_tok']}"}

    # 4. Authorized worker restart -> 200
    ok_res = tc.post(f"/api/v1/workers/{ctx['ca_id']}/restart", headers=h_va)
    assert ok_res.status_code == 200
    assert ok_res.json()["restarted"] is True

    # 5. Unauthorized worker restart (cross-venue -> 403, and same-venue responder without cameras.manage -> 403)
    assert tc.post(f"/api/v1/workers/{ctx['cb_id']}/restart", headers=h_va).status_code == 403
    assert tc.post(f"/api/v1/workers/{ctx['ca_id']}/restart", headers=h_resp).status_code == 403


def test_6_to_8_group_update_and_mixed_reorder_authorization(idor_env):
    tc, db_mod, ctx = idor_env
    h_va = {"Authorization": f"Bearer {ctx['va_tok']}"}
    from backend.app.models import CameraGroup

    # 6. Authorized group update -> 200
    ok_res = tc.patch(f"/api/v1/groups/{ctx['ga1_id']}", headers=h_va, json={"name": "Floor A1 Updated"})
    assert ok_res.status_code == 200
    assert ok_res.json()["name"] == "Floor A1 Updated"

    # 7. Unauthorized cross-venue group update -> 403
    assert tc.patch(f"/api/v1/groups/{ctx['gb1_id']}", headers=h_va, json={"name": "Hijacked Floor"}).status_code == 403

    # 8. Mixed-venue group reorder rejected atomically -> 403 and sort_order unchanged
    bad_reorder = tc.post(
        "/api/v1/groups/reorder",
        headers=h_va,
        json={"group_ids": [ctx["ga2_id"], ctx["gb1_id"], ctx["ga1_id"]]},
    )
    assert bad_reorder.status_code == 403
    with db_mod.SessionLocal() as db:
        ga1 = db.query(CameraGroup).filter(CameraGroup.id == ctx["ga1_id"]).first()
        assert ga1.sort_order == 0

    # Authorized reorder succeeds -> 200
    ok_reorder = tc.post("/api/v1/groups/reorder", headers=h_va, json={"group_ids": [ctx["ga2_id"], ctx["ga1_id"]]})
    assert ok_reorder.status_code == 200


def test_9_and_10_mobile_camera_revocation_authorization(idor_env):
    tc, _, ctx = idor_env
    h_va = {"Authorization": f"Bearer {ctx['va_tok']}"}
    h_resp = {"Authorization": f"Bearer {ctx['resp_tok']}"}

    # 10. Unauthorized mobile camera revocation (cross-venue -> 403, and responder without cameras.manage -> 403)
    assert tc.post(f"/api/v1/mobile/{ctx['mob_b_id']}/revoke", headers=h_va).status_code == 403
    assert tc.post(f"/api/v1/mobile/{ctx['mob_a_id']}/revoke", headers=h_resp).status_code == 403

    # 9. Authorized mobile camera revocation -> 200
    ok_res = tc.post(f"/api/v1/mobile/{ctx['mob_a_id']}/revoke", headers=h_va)
    assert ok_res.status_code == 200
    assert ok_res.json()["status"] == "revoked"
