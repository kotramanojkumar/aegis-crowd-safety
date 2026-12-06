"""Stage 5.1: Bounded adaptive multi-camera scheduler and performance metrics tests."""
from __future__ import annotations

import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_adaptive_scheduler_stride_priority_and_cleanup(monkeypatch: pytest.MonkeyPatch):
    from vision.scheduler import AdaptiveCameraScheduler

    sched = AdaptiveCameraScheduler(max_concurrent=2)
    monkeypatch.setattr(sched, "_cpu_percent", lambda: 35.0)

    # 1 camera, normal CPU -> stride 1
    assert sched.compute_stride("c1") == (1, False)

    # 4 cameras -> degraded stride 2 for normal, stride 1 for critical
    for cid in ("c2", "c3", "c4"):
        sched.register(cid)
    sched.set_priority("c1", "critical")
    assert sched.compute_stride("c1") == (1, False)
    assert sched.compute_stride("c2") == (2, True)

    # 6 cameras or high CPU -> stride 3 for normal, stride 1 for critical
    for cid in ("c5", "c6"):
        sched.register(cid)
    assert sched.compute_stride("c1") == (1, False)
    assert sched.compute_stride("c2") == (3, True)

    p95 = sched.record_inference("c1", 42.5)
    assert p95 == 42.5
    s = sched.summary()
    assert s["registered_cameras"] == 6
    assert s["degraded_cameras"] >= 1
    assert s["cameras"]["c1"]["last_inference_at"] != ""

    for cid in ("c1", "c2", "c3", "c4", "c5", "c6"):
        sched.unregister(cid)
    assert sched.summary()["registered_cameras"] == 0


def test_scheduler_enforces_concurrency_cap_and_timeout_counters():
    import threading
    import time
    from vision.scheduler import AdaptiveCameraScheduler

    sched = AdaptiveCameraScheduler(max_concurrent=2)
    sched.register("cam-a")
    sched.register("cam-b")
    sched.register("cam-c")

    assert sched.acquire_slot(timeout=0.1, camera_id="cam-a") is True
    assert sched.acquire_slot(timeout=0.1, camera_id="cam-b") is True

    # 3rd concurrent camera must timeout and NOT bypass max_concurrent=2
    t0 = time.perf_counter()
    assert sched.acquire_slot(timeout=0.06, camera_id="cam-c") is False
    assert (time.perf_counter() - t0) >= 0.04

    sched.mark_adaptive_skipped("cam-a")
    sched.mark_queue_overflow("cam-c")
    s = sched.summary()
    assert s["active_inferences"] == 2
    assert s["peak_concurrent_inferences"] == 2
    assert s["saturated"] is True
    assert s["scheduler_timeouts"] == 1
    assert s["saturation_events"] == 1
    assert s["cameras"]["cam-c"]["scheduler_timeouts"] == 1
    assert s["cameras"]["cam-c"]["queue_overflow_drops"] == 1
    assert s["cameras"]["cam-a"]["adaptive_skipped_frames"] == 1
    assert s["cameras"]["cam-a"]["dropped_frames"] == 0

    sched.release_slot()
    sched.release_slot()
    assert sched.summary()["active_inferences"] == 0

    # Safe stop_event wakeup during contention
    assert sched.acquire_slot(timeout=0.1, camera_id="cam-a") is True
    assert sched.acquire_slot(timeout=0.1, camera_id="cam-b") is True
    stop_ev = threading.Event()
    res: list[bool] = []

    def waiter():
        res.append(sched.acquire_slot(timeout=5.0, camera_id="cam-c", stop_event=stop_ev))

    th = threading.Thread(target=waiter)
    th.start()
    time.sleep(0.03)
    stop_ev.set()
    sched.unregister("cam-c")
    th.join(timeout=1.0)
    assert res == [False]
    sched.release_slot()
    sched.release_slot()


def test_camera_metrics_separated_drop_counters():
    from vision.pipeline import CameraMetrics, MobileCameraWorker

    m = CameraMetrics()
    assert m.adaptive_skipped_frames == 0
    assert m.capture_failed_frames == 0
    assert m.stale_frames_dropped == 0
    assert m.queue_overflow_drops == 0
    assert m.scheduler_timeouts == 0

    mw = MobileCameraWorker("mob-1")
    mw.record_stale_drop()
    assert mw.metrics.stale_frames_dropped == 1
    assert mw.metrics.dropped_frames == 1
    assert mw.metrics.adaptive_skipped_frames == 0
    assert mw.metrics.capture_failed_frames == 0


def test_scheduler_priority_aging_prevents_starvation():
    import threading
    import time
    from vision.scheduler import AdaptiveCameraScheduler

    sched = AdaptiveCameraScheduler(max_concurrent=1)
    sched.register("crit")
    sched.register("norm")
    sched.set_priority("crit", "critical")
    sched.set_priority("norm", "normal")

    stop_crit = threading.Event()
    norm_grants = 0

    def crit_flood():
        while not stop_crit.is_set():
            if sched.acquire_slot(timeout=0.2, camera_id="crit", stop_event=stop_crit):
                time.sleep(0.015)
                sched.release_slot()

    def norm_worker():
        nonlocal norm_grants
        for _ in range(10):
            if sched.acquire_slot(timeout=0.35, camera_id="norm", stop_event=stop_crit):
                norm_grants += 1
                time.sleep(0.01)
                sched.release_slot()

    t1 = threading.Thread(target=crit_flood)
    t2 = threading.Thread(target=crit_flood)
    tn = threading.Thread(target=norm_worker)
    t1.start()
    t2.start()
    tn.start()
    tn.join(timeout=5.0)
    stop_crit.set()
    t1.join(timeout=2.0)
    t2.join(timeout=2.0)
    assert norm_grants >= 1


def test_health_endpoint_exposes_scheduler_summary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s51.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage51-key-32bytes")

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
    with TestClient(app) as client:
        from backend.app.models import AdminAccount
        from backend.app.security import create_token, hash_password

        with db_mod.SessionLocal() as db:
            db.add(AdminAccount(id=str(uuid.uuid4()), username="s51_admin", password_hash=hash_password("Pass1234!"), role="super_admin", is_active=True))
            db.commit()

        hdr = {"Authorization": f"Bearer {create_token('s51_admin', 'access', 3600)}"}
        r = client.get("/api/v1/health", headers=hdr)
        assert r.status_code == 200
        body = r.json()
        assert "scheduler" in body
        assert "max_concurrent_inferences" in body["scheduler"]
