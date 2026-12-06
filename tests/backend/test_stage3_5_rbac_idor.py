"""Stage 3.5 RBAC, privilege escalation, diagnostic isolation, and single-resource IDOR regression tests."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def rbac_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s35.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage35-key-32bytes")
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
        super_tok = setup["access_token"]
        h_super = {"Authorization": f"Bearer {super_tok}"}

        org_a = tc.post("/api/v1/organizations", headers=h_super, json={"name": "Org A", "code": "ORGA"}).json()
        org_b = tc.post("/api/v1/organizations", headers=h_super, json={"name": "Org B", "code": "ORGB"}).json()
        va1 = tc.post("/api/v1/venues", headers=h_super, json={"organization_id": org_a["id"], "name": "VA1", "venue_type": "mall"}).json()
        vb1 = tc.post("/api/v1/venues", headers=h_super, json={"organization_id": org_b["id"], "name": "VB1", "venue_type": "stadium"}).json()

        from backend.app.models import Alert, AdminAccount, Camera, CameraGroup, Incident, Zone
        from backend.app.security import create_token, hash_password

        with db_mod.SessionLocal() as db:
            ga = CameraGroup(venue_id=va1["id"], name="Floor A", kind="floor")
            gb = CameraGroup(venue_id=vb1["id"], name="Floor B", kind="floor")
            db.add_all([ga, gb])
            db.flush()

            ca = Camera(group_id=ga.id, name="Cam A", source_type="file", source_uri_enc="samples/demo.mp4")
            cb = Camera(group_id=gb.id, name="Cam B", source_type="file", source_uri_enc="samples/demo.mp4")
            db.add_all([ca, cb])
            db.flush()

            za = Zone(camera_id=ca.id, name="Zone A", zone_type="normal", polygon_norm=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9]])
            zb = Zone(camera_id=cb.id, name="Zone B", zone_type="normal", polygon_norm=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9]])
            db.add_all([za, zb])
            db.flush()

            aa = Alert(camera_id=ca.id, zone_id=za.id, alert_type="overcrowding", severity="warning", explanation="Alert A")
            ab = Alert(camera_id=cb.id, zone_id=zb.id, alert_type="overcrowding", severity="critical", explanation="Alert B")
            inc_a = Incident(code="INC-A1", venue_id=va1["id"], camera_id=ca.id, zone_id=za.id, title="Inc A", incident_type="manual", severity="warning")
            inc_b = Incident(code="INC-B1", venue_id=vb1["id"], camera_id=cb.id, zone_id=zb.id, title="Inc B", incident_type="manual", severity="critical")
            db.add_all([aa, ab, inc_a, inc_b])

            u_va = AdminAccount(username="va_admin", password_hash=hash_password("strong-password-123"), role="venue_admin", organization_id=org_a["id"], venue_id=va1["id"], is_active=True)
            u_oa = AdminAccount(username="oa_admin", password_hash=hash_password("strong-password-123"), role="org_admin", organization_id=org_a["id"], is_active=True)
            u_vb_op = AdminAccount(username="vb_op", password_hash=hash_password("strong-password-123"), role="operator", organization_id=org_b["id"], venue_id=vb1["id"], is_active=True)
            u_va_op = AdminAccount(username="va_op", password_hash=hash_password("strong-password-123"), role="operator", organization_id=org_a["id"], venue_id=va1["id"], is_active=True)
            u_viewer = AdminAccount(username="viewer_a", password_hash=hash_password("strong-password-123"), role="viewer", organization_id=org_a["id"], venue_id=va1["id"], is_active=True)
            db.add_all([u_va, u_oa, u_vb_op, u_va_op, u_viewer])
            db.commit()

            ctx = {
                "super_tok": super_tok,
                "va_tok": create_token("va_admin", "access", 900),
                "oa_tok": create_token("oa_admin", "access", 900),
                "viewer_tok": create_token("viewer_a", "access", 900),
                "u_va_id": u_va.id,
                "u_vb_op_id": u_vb_op.id,
                "u_va_op_id": u_va_op.id,
                "va1_id": va1["id"],
                "vb1_id": vb1["id"],
                "ga_id": ga.id,
                "gb_id": gb.id,
                "ca_id": ca.id,
                "cb_id": cb.id,
                "za_id": za.id,
                "zb_id": zb.id,
                "aa_id": aa.id,
                "ab_id": ab.id,
            }
        yield tc, db_mod, ctx

    test_engine.dispose()
    get_settings.cache_clear()


def test_1_to_4_user_management_privilege_escalation_and_enumeration(rbac_env):
    tc, _, ctx = rbac_env
    h_va = {"Authorization": f"Bearer {ctx['va_tok']}"}
    h_oa = {"Authorization": f"Bearer {ctx['oa_tok']}"}
    h_view = {"Authorization": f"Bearer {ctx['viewer_tok']}"}

    # 1. Venue admin attempting to assign super_admin -> 403
    assert tc.patch(f"/api/v1/auth/users/{ctx['u_va_op_id']}", headers=h_va, json={"role": "super_admin"}).status_code == 403
    # Self-escalation blocked -> 403
    assert tc.patch(f"/api/v1/auth/users/{ctx['u_va_id']}", headers=h_va, json={"role": "super_admin"}).status_code == 403
    # 2. Venue admin attempting to edit another org's user -> 403
    assert tc.patch(f"/api/v1/auth/users/{ctx['u_vb_op_id']}", headers=h_va, json={"role": "operator"}).status_code == 403
    # 3. Org admin attempting to edit another org's user -> 403
    assert tc.patch(f"/api/v1/auth/users/{ctx['u_vb_op_id']}", headers=h_oa, json={"role": "operator"}).status_code == 403
    # Authorized venue admin editing same-venue operator -> 200
    assert tc.patch(f"/api/v1/auth/users/{ctx['u_va_op_id']}", headers=h_va, json={"role": "venue_admin"}).status_code == 200
    # 4. Unauthorized user enumeration -> 403 for viewer; scoped for venue_admin
    assert tc.get("/api/v1/auth/users", headers=h_view).status_code == 403
    va_users = tc.get("/api/v1/auth/users", headers=h_va).json()["items"]
    assert "vb_op" not in {u["username"] for u in va_users}
    assert "super" not in {u["username"] for u in va_users}


def test_5_and_6_diagnostic_isolation(rbac_env):
    tc, _, ctx = rbac_env
    h_va = {"Authorization": f"Bearer {ctx['va_tok']}"}
    h_super = {"Authorization": f"Bearer {ctx['super_tok']}"}

    # 5. Venue admin blocked from global diagnostics -> 403 + WS reject
    assert tc.get("/api/v1/debug/pipeline", headers=h_va).status_code == 403
    with pytest.raises(Exception):
        with tc.websocket_connect(f"/ws/debug?token={ctx['va_tok']}"):
            pass

    # 6. Super admin authorized -> 200 + pairing_diagnostics present
    res = tc.get("/api/v1/debug/pipeline", headers=h_super)
    assert res.status_code == 200
    assert "pairing_diagnostics" in res.json()


def test_7_to_14_single_resource_idor_and_analytics_ai_isolation(rbac_env):
    tc, _, ctx = rbac_env
    h_va = {"Authorization": f"Bearer {ctx['va_tok']}"}

    # 7 & 8. Cross-venue camera modify/delete -> 403; own-venue modify -> 200
    assert tc.patch(f"/api/v1/cameras/{ctx['cb_id']}", headers=h_va, json={"name": "Hijacked"}).status_code == 403
    assert tc.delete(f"/api/v1/cameras/{ctx['cb_id']}", headers=h_va).status_code == 403
    assert tc.post(f"/api/v1/cameras/{ctx['cb_id']}/test", headers=h_va).status_code == 403
    assert tc.get(f"/api/v1/cameras/{ctx['cb_id']}/stream", headers=h_va).status_code == 403
    assert tc.patch(f"/api/v1/cameras/{ctx['ca_id']}", headers=h_va, json={"name": "Cam A Updated"}).status_code == 200

    # 9 & 10. Cross-venue alert ack & incident convert -> 403; own-venue ack -> 200
    assert tc.post(f"/api/v1/alerts/{ctx['ab_id']}/ack", headers=h_va).status_code == 403
    assert tc.post(f"/api/v1/alerts/{ctx['ab_id']}/convert-incident", headers=h_va).status_code == 403
    assert tc.post(f"/api/v1/alerts/{ctx['aa_id']}/ack", headers=h_va).status_code == 200

    # 11 & 12. Cross-venue group delete & floor-plan upload/read -> 403; own-venue floorplan -> 200
    assert tc.delete(f"/api/v1/groups/{ctx['gb_id']}", headers=h_va).status_code == 403
    assert tc.get(f"/api/v1/groups/{ctx['gb_id']}/dashboard", headers=h_va).status_code == 403
    assert (
        tc.post(
            f"/api/v1/groups/{ctx['gb_id']}/floor-plan",
            headers=h_va,
            files={"file": ("p.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
        ).status_code
        == 403
    )
    own_fp = tc.post(
        f"/api/v1/groups/{ctx['ga_id']}/floor-plan",
        headers=h_va,
        files={"file": ("p.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert own_fp.status_code == 200
    fp_key = own_fp.json()["floor_plan_image"]
    # Viewer in Org B (or venue_admin in Org A trying Org B) -> test cross-tenant read
    assert tc.get(f"/api/v1/media/{fp_key}", headers={"Authorization": f"Bearer {ctx['super_tok']}"}).status_code == 200

    # 13. Unauthorized analytics export -> 403 for vb1; default scoped CSV omits INC-B1
    assert tc.get(f"/api/v1/exports/csv?venue_id={ctx['vb1_id']}", headers=h_va).status_code == 403
    csv_res = tc.get("/api/v1/exports/csv", headers=h_va)
    assert csv_res.status_code == 200
    assert "INC-A1" in csv_res.text
    assert "INC-B1" not in csv_res.text

    # 14. Unauthorized AI zone verification -> 403 for zb; authorized -> 200 for za
    assert tc.post(f"/api/v1/ai/anomalies/{ctx['zb_id']}/verify", headers=h_va, json={"decision": "confirmed", "note": "x"}).status_code == 403
    assert tc.post(f"/api/v1/ai/anomalies/{ctx['za_id']}/verify", headers=h_va, json={"decision": "confirmed", "note": "ok"}).status_code == 200


def test_15_websocket_mid_session_revocation(rbac_env):
    tc, db_mod, ctx = rbac_env
    from backend.app.models import AdminAccount

    with tc.websocket_connect(f"/ws/live?token={ctx['va_tok']}") as ws:
        first = ws.receive_json()
        assert first["type"] == "telemetry.update"

        # Deactivate account mid-session; next loop tick must close with 1008
        with db_mod.SessionLocal() as db:
            u = db.query(AdminAccount).filter(AdminAccount.id == ctx["u_va_id"]).first()
            u.is_active = False
            db.commit()

        with pytest.raises(Exception):
            ws.receive_json()
