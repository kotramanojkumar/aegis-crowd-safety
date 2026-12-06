import csv
import json
import os
import statistics
import tempfile
import time
import uuid
from pathlib import Path
import numpy as np
import psutil

from vision.pipeline import CameraStreamWorker, PersonTracker
from vision.scheduler import get_scheduler

SAMPLE = "samples/demo_crowd.mp4"
MODEL = "models/person-detector.pt"

warm = PersonTracker(model_path=MODEL)
warm.detect_and_track(np.zeros((360, 640, 3), dtype=np.uint8))
proc = psutil.Process(os.getpid())

# --- Stage 7.8: Scalability N=1, 2, 4 (2 trials each) + N=6 max feasible stress ---
scale_trials = []
for n in (1, 2, 4, 6):
    trials = 1 if n == 6 else 2
    for tr in range(1, trials + 1):
        sched = get_scheduler()
        with sched._lock:
            sched._total_timeouts = 0
            sched._saturation_events = 0
            sched._peak_concurrent = 0
        psutil.cpu_percent(interval=None)
        rss0 = round(proc.memory_info().rss / (1024 * 1024), 2)
        workers = [CameraStreamWorker(f"sc-{n}-{tr}-{i}", "file", SAMPLE, MODEL) for i in range(n)]
        for w in workers:
            w.start()
        cpus = []
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 6.0:
            time.sleep(0.5)
            cpus.append(psutil.cpu_percent(interval=None))
        rss1 = round(proc.memory_info().rss / (1024 * 1024), 2)
        s = sched.summary()
        per_fps = [round(w.metrics.fps, 2) for w in workers]
        all_lats = []
        for w in workers:
            all_lats.extend(list(sched._cameras.get(w.camera_id, {}).get("latencies_ms", [])))
        all_lats.sort()
        row = {
            "streams": n,
            "trial": tr,
            "agg_fps": round(sum(per_fps), 2),
            "per_cam_fps_mean": round(statistics.mean(per_fps), 2),
            "p50_ms": round(statistics.median(all_lats), 2) if all_lats else 0.0,
            "p95_ms": round(all_lats[min(len(all_lats) - 1, int(0.95 * len(all_lats)))], 2) if all_lats else 0.0,
            "p99_ms": round(all_lats[min(len(all_lats) - 1, int(0.99 * len(all_lats)))], 2) if all_lats else 0.0,
            "total_drops": sum(w.metrics.dropped_frames for w in workers),
            "total_adaptive_skips": sum(w.metrics.adaptive_skipped_frames for w in workers),
            "scheduler_timeouts": s["scheduler_timeouts"],
            "peak_conc": s["peak_concurrent_inferences"],
            "cpu_mean_pct": round(statistics.mean(cpus), 1),
            "rss_start_mb": rss0,
            "rss_end_mb": rss1,
        }
        for w in workers:
            w.stop()
        scale_trials.append(row)
        time.sleep(0.5)

# --- Stage 7.9: End-to-End 5 Integration Scenarios (Isolated Temp SQLite DB) ---
e2e_results = {}
with tempfile.TemporaryDirectory() as td:
    db_path = Path(td) / "e2e_stage79.sqlite3"
    os.environ["CS_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["CS_JWT_SECRET"] = "stage79-e2e-validation-secret-32b!"
    from fastapi.testclient import TestClient
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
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
            org = Organization(id=str(uuid.uuid4()), code="stage7-org", name="Stage7 Org")
            v1 = Venue(id=str(uuid.uuid4()), organization_id=org.id, name="Venue Alpha", venue_type="stadium", address="A")
            v2 = Venue(id=str(uuid.uuid4()), organization_id=org.id, name="Venue Beta", venue_type="transit", address="B")
            db.add_all([org, v1, v2])
            db.add(AdminAccount(id=str(uuid.uuid4()), username="s7_super", password_hash=hash_password("Pass1234!"), role="super_admin", organization_id=org.id, is_active=True))
            db.add(AdminAccount(id=str(uuid.uuid4()), username="s7_va", password_hash=hash_password("Pass1234!"), role="venue_admin", organization_id=org.id, venue_id=v1.id, is_active=True))
            db.commit()
            v1_id, v2_id = v1.id, v2.id

        hdr_super = {"Authorization": f"Bearer {create_token('s7_super', 'access', 3600)}"}
        hdr_v1 = {"Authorization": f"Bearer {create_token('s7_va', 'access', 3600)}"}

        # Scenario 1 & 4: Create camera in Venue 1 and Venue 2, verify isolation + live analytics + WS latency
        t_s1 = time.perf_counter()
        c1 = client.post("/api/v1/cameras", json={"name": "Gate 1", "source_type": "file", "source_uri": SAMPLE, "venue_id": v1_id}, headers=hdr_super).json()
        c2 = client.post("/api/v1/cameras", json={"name": "Gate 2", "source_type": "file", "source_uri": SAMPLE, "venue_id": v2_id}, headers=hdr_super).json()
        live_v1 = client.get(f"/api/v1/analytics/live?venue_id={v1_id}", headers=hdr_v1)
        cross_v2 = client.get(f"/api/v1/cameras/{c2['id']}", headers=hdr_v1)
        with client.websocket_connect(f"/ws/live?token={create_token('s7_va', 'access', 3600)}&venue_id={v1_id}") as ws:
            t_ws0 = time.perf_counter()
            ws_msg = ws.receive_json()
            ws_lat_ms = round((time.perf_counter() - t_ws0) * 1000.0, 2)
        e2e_results["sc1_live_and_ws"] = {
            "live_status": live_v1.status_code,
            "ws_type": ws_msg.get("type"),
            "ws_first_frame_ms": ws_lat_ms,
            "total_ms": round((time.perf_counter() - t_s1) * 1000.0, 2),
        }
        e2e_results["sc4_venue_isolation"] = {"v1_access_v2_cam_status": cross_v2.status_code}

        # Scenario 2 & 5: Create incident, responder, dispatch via one-time link, accept & resolve
        t_s2 = time.perf_counter()
        inc = client.post("/api/v1/incidents", json={"title": "Counterflow Gate 1", "incident_type": "counterflow", "severity": "critical", "summary": "Test", "camera_id": c1["id"], "venue_id": v1_id}, headers=hdr_super).json()
        resp = client.post("/api/v1/responders", json={"name": "Lead Guard", "team": "security", "phone": "555-0199", "email": "g@ex.com", "venue_id": v1_id}, headers=hdr_super).json()
        disp = client.post(f"/api/v1/incidents/{inc['id']}/dispatch", json={"responder_id": resp["id"], "notes": "Proceed to Gate 1"}, headers=hdr_super).json()
        tok = disp.get("token") or disp.get("respond_url", "").split("/")[-1]
        r_get = client.get(f"/api/v1/respond/{tok}")
        r_upd = client.post(f"/api/v1/respond/{tok}/status", json={"status": "arrived", "note": "On scene"})
        client.post(f"/api/v1/incidents/{inc['id']}/transition", json={"to_status": "in_progress", "note": "Responding"}, headers=hdr_super)
        r_res = client.post(f"/api/v1/incidents/{inc['id']}/transition", json={"to_status": "resolved", "note": "Cleared"}, headers=hdr_super)
        e2e_results["sc2_sc5_incident_dispatch_resolve"] = {
            "incident_id": inc["id"],
            "token_page_status": r_get.status_code,
            "responder_update_status": r_upd.status_code,
            "resolve_status": r_res.status_code,
            "resolved_state": r_res.json().get("status"),
            "elapsed_ms": round((time.perf_counter() - t_s2) * 1000.0, 2),
        }

        # Scenario 3: Camera stop/disconnect & restart
        r_stop = client.post(f"/api/v1/cameras/{c1['id']}/stop", headers=hdr_super)
        r_start = client.post(f"/api/v1/cameras/{c1['id']}/start", headers=hdr_super)
        client.post(f"/api/v1/cameras/{c1['id']}/stop", headers=hdr_super)
        client.post(f"/api/v1/cameras/{c2['id']}/stop", headers=hdr_super)
        e2e_results["sc3_disconnect_reconnect"] = {"stop_status": r_stop.status_code, "restart_status": r_start.status_code}
    finally:
        eng.dispose()

out = {"scalability_trials": scale_trials, "e2e_scenarios": e2e_results}
Path("experiments/stage7/stage7_8_9_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
with open("experiments/stage7/stage7_8_scalability.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(scale_trials[0].keys()))
    w.writeheader()
    w.writerows(scale_trials)
print(json.dumps(out, indent=2))
