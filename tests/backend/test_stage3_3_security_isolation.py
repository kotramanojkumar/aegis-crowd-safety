"""Stage 3.3 security & multi-venue isolation tests."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def isolated_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s33.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage33-key-32b")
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
        res = tc.post("/api/v1/auth/setup", json={"username": "super", "password": "strong-password-123"})
        super_token = res.json()["access_token"]
        yield tc, super_token, db_mod

    test_engine.dispose()
    get_settings.cache_clear()


def test_p0_1_multi_venue_camera_zone_alert_live_and_ws_isolation(isolated_client):
    tc, super_token, db_mod = isolated_client
    h_super = {"Authorization": f"Bearer {super_token}"}

    # Create Organization + 2 Venues
    org = tc.post("/api/v1/organizations", headers=h_super, json={"name": "Org A", "code": "ORGA"}).json()
    v1 = tc.post("/api/v1/venues", headers=h_super, json={"organization_id": org["id"], "name": "Venue One", "venue_type": "mall"}).json()
    v2 = tc.post("/api/v1/venues", headers=h_super, json={"organization_id": org["id"], "name": "Venue Two", "venue_type": "stadium"}).json()

    # Create groups in each venue and link separate cameras/zones/alerts
    from backend.app.models import Alert, AdminAccount, Camera, CameraGroup, VenueMembership, Zone
    from backend.app.security import create_token, hash_password

    with db_mod.SessionLocal() as db:
        g1 = CameraGroup(venue_id=v1["id"], name="V1 Floor", kind="floor")
        g2 = CameraGroup(venue_id=v2["id"], name="V2 Floor", kind="floor")
        db.add_all([g1, g2])
        db.flush()

        c1 = Camera(group_id=g1.id, name="Cam V1", source_type="file", source_uri_enc="samples/demo.mp4")
        c2 = Camera(group_id=g2.id, name="Cam V2", source_type="file", source_uri_enc="samples/demo.mp4")
        db.add_all([c1, c2])
        db.flush()

        z1 = Zone(camera_id=c1.id, name="Zone V1", zone_type="normal", polygon_norm=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9]])
        z2 = Zone(camera_id=c2.id, name="Zone V2", zone_type="normal", polygon_norm=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9]])
        db.add_all([z1, z2])
        db.flush()

        a1 = Alert(camera_id=c1.id, zone_id=z1.id, alert_type="overcrowding", severity="warning", explanation="V1 alert")
        a2 = Alert(camera_id=c2.id, zone_id=z2.id, alert_type="overcrowding", severity="critical", explanation="V2 alert")
        db.add_all([a1, a2])

        # Venue-scoped operator with access ONLY to V1
        u_v1 = AdminAccount(
            username="v1_operator",
            password_hash=hash_password("strong-password-123"),
            role="venue_admin",
            organization_id=org["id"],
            venue_id=v1["id"],
            is_active=True,
        )
        # Multi-venue user with explicit access to V1 and V2
        u_multi = AdminAccount(
            username="multi_mgr",
            password_hash=hash_password("strong-password-123"),
            role="venue_admin",
            organization_id=org["id"],
            venue_id=v1["id"],
            is_active=True,
        )
        db.add_all([u_v1, u_multi])
        db.flush()
        db.add(VenueMembership(user_id=u_multi.id, venue_id=v2["id"], role_code="venue_admin", is_active=True))
        db.commit()
        v1_id, v2_id = v1["id"], v2["id"]
        c1_id, c2_id = c1.id, c2.id

    tok_v1 = create_token("v1_operator", "access", 900)
    h_v1 = {"Authorization": f"Bearer {tok_v1}"}
    tok_multi = create_token("multi_mgr", "access", 900)
    h_multi = {"Authorization": f"Bearer {tok_multi}"}

    # 1. User accessing authorized venue V1 sees only V1 camera/zone/alert/live
    cams_v1 = tc.get("/api/v1/cameras", headers=h_v1).json()["items"]
    assert [c["id"] for c in cams_v1] == [c1_id]
    zones_v1 = tc.get("/api/v1/zones", headers=h_v1).json()["items"]
    assert [z["name"] for z in zones_v1] == ["Zone V1"]
    alerts_v1 = tc.get("/api/v1/alerts", headers=h_v1).json()["items"]
    assert [a["explanation"] for a in alerts_v1] == ["V1 alert"]
    live_v1 = tc.get("/api/v1/analytics/live", headers=h_v1).json()
    assert [c["camera_id"] for c in live_v1["cameras"]] == [c1_id]
    assert live_v1["venue"]["active_alerts"] == 1

    # 2 & 4. User attempting to access or manually tamper venue_id=V2 is denied (403)
    assert tc.get(f"/api/v1/cameras?venue_id={v2_id}", headers=h_v1).status_code == 403
    assert tc.get(f"/api/v1/zones?venue_id={v2_id}", headers=h_v1).status_code == 403
    assert tc.get(f"/api/v1/alerts?venue_id={v2_id}", headers=h_v1).status_code == 403
    assert tc.get(f"/api/v1/analytics/live?venue_id={v2_id}", headers=h_v1).status_code == 403
    assert tc.post(f"/api/v1/venues/{v2_id}/switch", headers=h_v1).status_code == 403
    # Cross-venue zone creation on C2 is also blocked
    assert (
        tc.post(
            "/api/v1/zones",
            headers=h_v1,
            json={"camera_id": c2_id, "name": "Evil Zone", "zone_type": "normal", "polygon_norm": [[0.1, 0.1], [0.8, 0.1], [0.8, 0.8]]},
        ).status_code
        == 403
    )

    # 3. User switching between authorized venues V1 <-> V2 gets strictly scoped data
    assert tc.post(f"/api/v1/venues/{v2_id}/switch", headers=h_multi).status_code == 200
    cams_m_v2 = tc.get(f"/api/v1/cameras?venue_id={v2_id}", headers=h_multi).json()["items"]
    assert [c["id"] for c in cams_m_v2] == [c2_id]
    live_m_v2 = tc.get(f"/api/v1/analytics/live?venue_id={v2_id}", headers=h_multi).json()
    assert [c["camera_id"] for c in live_m_v2["cameras"]] == [c2_id]

    # 5 & 7. WebSocket telemetry isolation and venue authorization
    with tc.websocket_connect(f"/ws/live?token={tok_v1}") as ws:
        msg = ws.receive_json()
        assert [c["camera_id"] for c in msg["payload"]["cameras"]] == [c1_id]
        assert msg["payload"]["venue"]["active_alerts"] == 1

    with pytest.raises(Exception):
        with tc.websocket_connect(f"/ws/live?token={tok_v1}&venue_id={v2_id}"):
            pass

    # Super admin retains platform-wide access across all venues
    all_cams = tc.get("/api/v1/cameras", headers=h_super).json()["items"]
    assert {c["id"] for c in all_cams} == {c1_id, c2_id}


def test_p0_2_debug_authorization_roles_revoked_and_ws(isolated_client):
    tc, super_token, db_mod = isolated_client
    from backend.app.models import AdminAccount
    from backend.app.security import create_token, hash_password

    with db_mod.SessionLocal() as db:
        non_admin = AdminAccount(
            username="viewer_user",
            password_hash=hash_password("strong-password-123"),
            role="viewer",
            is_active=True,
        )
        revoked_admin = AdminAccount(
            username="revoked_admin",
            password_hash=hash_password("strong-password-123"),
            role="super_admin",
            is_active=False,
        )
        db.add_all([non_admin, revoked_admin])
        db.commit()

    tok_viewer = create_token("viewer_user", "access", 900)
    tok_revoked = create_token("revoked_admin", "access", 900)

    # 1. Unauthenticated -> 401 + WS rejected
    assert tc.get("/api/v1/debug/pipeline").status_code == 401
    with pytest.raises(Exception):
        with tc.websocket_connect("/ws/debug"):
            pass

    # 2. Authenticated non-admin -> 403 + WS rejected
    assert tc.get("/api/v1/debug/pipeline", headers={"Authorization": f"Bearer {tok_viewer}"}).status_code == 403
    with pytest.raises(Exception):
        with tc.websocket_connect(f"/ws/debug?token={tok_viewer}"):
            pass

    # 4. Revoked/inactive admin -> 401 + WS rejected
    assert tc.get("/api/v1/debug/pipeline", headers={"Authorization": f"Bearer {tok_revoked}"}).status_code == 401
    with pytest.raises(Exception):
        with tc.websocket_connect(f"/ws/debug?token={tok_revoked}"):
            pass

    # 3 & 5. Authorized administrator -> 200 + WS receives debug.update
    ok_res = tc.get("/api/v1/debug/pipeline", headers={"Authorization": f"Bearer {super_token}"})
    assert ok_res.status_code == 200
    with tc.websocket_connect(f"/ws/debug?token={super_token}") as ws:
        msg = ws.receive_json()
        assert msg["type"] == "debug.update"


def test_p1_zone_patch_editing_preserves_polygon_and_tripwires(isolated_client):
    tc, super_token, _ = isolated_client
    h = {"Authorization": f"Bearer {super_token}"}

    cam = tc.post("/api/v1/cameras", headers=h, json={"name": "Edit Cam", "source_type": "file", "source_uri": "samples/demo.mp4"}).json()
    orig_poly = [[0.1, 0.1], [0.8, 0.1], [0.8, 0.8], [0.1, 0.8]]
    zone = tc.post(
        "/api/v1/zones",
        headers=h,
        json={
            "camera_id": cam["id"],
            "name": "Original Zone",
            "zone_type": "normal",
            "polygon_norm": orig_poly,
            "area_sqm": 25.0,
            "max_occupancy": 20,
            "density_limit": 3.0,
            "is_calibrated": True,
        },
    ).json()
    tw = tc.post(
        "/api/v1/tripwires",
        headers=h,
        json={"camera_id": cam["id"], "name": "Gate Line", "line_norm": [[0.2, 0.5], [0.8, 0.5]]},
    ).json()

    patch_res = tc.patch(
        f"/api/v1/zones/{zone['id']}",
        headers=h,
        json={"name": "Updated Zone", "zone_type": "high_density", "area_sqm": 40.0, "max_occupancy": 35, "density_limit": 2.5},
    )
    assert patch_res.status_code == 200
    updated = patch_res.json()
    assert updated["name"] == "Updated Zone"
    assert updated["zone_type"] == "high_density"
    assert updated["area_sqm"] == 40.0
    assert updated["max_occupancy"] == 35
    assert updated["density_limit"] == 2.5
    assert updated["polygon_norm"] == orig_poly

    tws = tc.get(f"/api/v1/tripwires?camera_id={cam['id']}", headers=h).json()["items"]
    assert len(tws) == 1 and tws[0]["id"] == tw["id"]
