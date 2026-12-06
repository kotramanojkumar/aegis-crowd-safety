import json
import os
import tempfile
import time
import uuid
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

with tempfile.TemporaryDirectory() as td:
    db_path = Path(td) / "e2e79b.sqlite3"
    os.environ["CS_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["CS_JWT_SECRET"] = "stage79-e2e-validation-secret-32b!"
    from backend.app.config import get_settings
    from backend.app import db as db_mod
    from backend.app.models import AdminAccount, Organization, Venue
    from backend.app.security import create_token, hash_password

    get_settings.cache_clear()
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = eng
    db_mod.SessionLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    from backend.app.main import create_app

    app = create_app()
    try:
        with TestClient(app) as client:
            with db_mod.SessionLocal() as db:
                org = Organization(id=str(uuid.uuid4()), code="s79-org", name="Stage7 Org")
                v1 = Venue(id=str(uuid.uuid4()), organization_id=org.id, name="Venue Alpha", venue_type="stadium", address="A")
                v2 = Venue(id=str(uuid.uuid4()), organization_id=org.id, name="Venue Beta", venue_type="transit", address="B")
                db.add_all([org, v1, v2])
                db.add(AdminAccount(id=str(uuid.uuid4()), username="s79_super", password_hash=hash_password("Pass1234!"), role="super_admin", organization_id=org.id, is_active=True))
                db.add(AdminAccount(id=str(uuid.uuid4()), username="s79_va", password_hash=hash_password("Pass1234!"), role="venue_admin", organization_id=org.id, venue_id=v1.id, is_active=True))
                db.commit()
                v1_id, v2_id = v1.id, v2.id

            hdr_super = {"Authorization": f"Bearer {create_token('s79_super', 'access', 3600)}"}
            hdr_v1 = {"Authorization": f"Bearer {create_token('s79_va', 'access', 3600)}"}

            c1 = client.post("/api/v1/cameras", json={"name": "Gate 1", "source_type": "file", "source_uri": "samples/demo_crowd.mp4", "venue_id": v1_id}, headers=hdr_super).json()
            c2 = client.post("/api/v1/cameras", json={"name": "Gate 2", "source_type": "file", "source_uri": "samples/demo_crowd.mp4", "venue_id": v2_id}, headers=hdr_super).json()
            live_v1 = client.get(f"/api/v1/analytics/live?venue_id={v1_id}", headers=hdr_v1)
            cross_v2 = client.get(f"/api/v1/cameras/{c2['id']}", headers=hdr_v1)
            with client.websocket_connect(f"/ws/live?token={create_token('s79_va', 'access', 3600)}&venue_id={v1_id}") as ws:
                t_ws0 = time.perf_counter()
                ws_msg = ws.receive_json()
                ws_ms = round((time.perf_counter() - t_ws0) * 1000.0, 2)

            inc = client.post("/api/v1/incidents", json={"title": "Counterflow Gate 1", "incident_type": "counterflow", "severity": "critical", "summary": "Test", "camera_id": c1["id"], "venue_id": v1_id}, headers=hdr_super).json()
            resp = client.post("/api/v1/responders", json={"name": "Lead Guard", "team": "security", "phone": "555-0199", "email": "g@ex.com", "venue_id": v1_id}, headers=hdr_super).json()
            disp = client.post(f"/api/v1/incidents/{inc['id']}/dispatch", json={"responder_id": resp["id"], "notes": "Proceed to Gate 1"}, headers=hdr_super).json()
            # Extract token from response (respond_link / token / assignments)
            tok = disp.get("token") or disp.get("responder_token") or (disp.get("respond_link") or "").split("/")[-1] or (disp.get("respond_url") or "").split("/")[-1]
            r_get = client.get(f"/api/v1/respond/{tok}")
            r_upd = client.post(f"/api/v1/respond/{tok}", json={"status": "arrived", "note": "On scene"})
            client.post(f"/api/v1/incidents/{inc['id']}/transition", json={"to_status": "in_progress", "note": "Responding"}, headers=hdr_super)
            r_res = client.post(f"/api/v1/incidents/{inc['id']}/transition", json={"to_status": "resolved", "note": "Cleared"}, headers=hdr_super)

            r_restart = client.post(f"/api/v1/workers/{c1['id']}/restart", headers=hdr_super)
            client.delete(f"/api/v1/cameras/{c1['id']}", headers=hdr_super)
            client.delete(f"/api/v1/cameras/{c2['id']}", headers=hdr_super)

            res = {
                "sc1_live_ws": {"live_status": live_v1.status_code, "ws_type": ws_msg.get("type"), "ws_first_frame_ms": ws_ms},
                "sc2_sc5_dispatch_resolve": {
                    "dispatch_keys": list(disp.keys()),
                    "token_len": len(tok),
                    "respond_get_status": r_get.status_code,
                    "respond_post_status": r_upd.status_code,
                    "resolve_status": r_res.status_code,
                    "resolved_state": r_res.json().get("status"),
                },
                "sc3_worker_restart": {"restart_status": r_restart.status_code},
                "sc4_venue_isolation": {"v1_access_v2_cam_status": cross_v2.status_code},
            }
            Path("experiments/stage7/stage7_9_e2e_results.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
            print(json.dumps(res, indent=2))
    finally:
        eng.dispose()
