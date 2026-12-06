"""Stage 4.1 Phase 6: Mobile non-blocking ingest, stale-frame drop, dispatch sync, and honest push status tests."""
from __future__ import annotations

import uuid
from pathlib import Path

import cv2
import numpy as np
import pytest
from fastapi.testclient import TestClient


def test_phase6_mobile_stale_drop_and_responder_dispatch_sync(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s41_p6.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage41-key-32bytes")

    from backend.app.config import get_settings
    from backend.app import db as db_mod, vision_bridge as vb
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    get_settings.cache_clear()
    test_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as client:
        from backend.app.models import AdminAccount, Camera, DispatchAssignment, Incident, Responder
        from backend.app.security import create_token, hash_password

        with db_mod.SessionLocal() as db:
            admin = AdminAccount(
                id=str(uuid.uuid4()),
                username="p6_admin",
                password_hash=hash_password("Pass1234!"),
                role="super_admin",
                is_active=True,
            )
            resp_user = AdminAccount(
                id=str(uuid.uuid4()),
                username="p6_resp_user",
                password_hash=hash_password("Pass1234!"),
                role="responder",
                is_active=True,
            )
            cam = Camera(id=str(uuid.uuid4()), name="Mob6", source_type="mobile", source_uri_enc="", status="online")
            inc = Incident(id=str(uuid.uuid4()), code="INC-P6-1", title="Test P6", incident_type="overcrowding", severity="high")
            resp = Responder(id=str(uuid.uuid4()), name="R6", account_username="p6_resp_user", role="responder", team="security")
            db.add_all([admin, resp_user, cam, inc, resp])
            db.commit()
            cam_id, inc_id, resp_id = cam.id, inc.id, resp.id

        h_admin = {"Authorization": f"Bearer {create_token('p6_admin', 'access', 3600)}"}
        h_resp = {"Authorization": f"Bearer {create_token('p6_resp_user', 'access', 3600)}"}

        # 1. Honest Web Push status
        r_push = client.get("/api/v1/pwa/push/status", headers=h_resp)
        assert r_push.status_code == 200
        assert r_push.json()["delivery_implemented"] is False

        # 2. Pair a mobile camera via real API & verify stale-frame drop when _infer_lock is held
        r_pair = client.post("/api/v1/mobile/pair", json={}, headers=h_admin)
        assert r_pair.status_code == 201
        pair_tok = r_pair.json()["pair_token"]
        r_conn = client.post("/api/v1/mobile/connect", json={"device_name": "Phone6"}, headers={"Authorization": f"Pair {pair_tok}"})
        assert r_conn.status_code == 200
        paired_cam_id = r_conn.json()["camera_id"]
        ingest_tok = r_conn.json()["ingest_token"]

        w = vb.start_mobile_worker(paired_cam_id)
        ok, buf = cv2.imencode(".jpg", np.zeros((60, 80, 3), dtype=np.uint8))
        assert ok
        w._infer_lock.acquire()
        try:
            r_drop = client.post(
                f"/api/v1/mobile/{paired_cam_id}/frame",
                content=buf.tobytes(),
                headers={"Authorization": f"Bearer {ingest_tok}"},
            )
            assert r_drop.status_code == 200
            assert r_drop.json()["dropped_stale"] is True
        finally:
            w._infer_lock.release()
            vb.stop_all_workers()

        # 3. Unified DispatchAssignment + legacy /respond/{token} sync
        r_d = client.post(
            "/api/v1/dispatches",
            json={"incident_id": inc_id, "responder_id": resp_id, "initial_status": "dispatched"},
            headers=h_admin,
        )
        assert r_d.status_code == 201
        assignment_id = r_d.json()["id"]

        r_leg = client.post(f"/api/v1/incidents/{inc_id}/dispatch", json={"responder_id": resp_id}, headers=h_admin)
        assert r_leg.status_code == 201
        tok = r_leg.json()["dispatches"][0]["respond_url"].split("/respond/")[-1]

        r_act = client.post(f"/api/v1/respond/{tok}", json={"action": "accept", "eta_minutes": 3})
        assert r_act.status_code == 200

        with db_mod.SessionLocal() as db:
            a = db.query(DispatchAssignment).filter(DispatchAssignment.id == assignment_id).first()
            assert a is not None
            assert a.status == "accepted"
