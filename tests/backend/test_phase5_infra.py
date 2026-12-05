"""Phase 5 tests: Cache isolation/invalidation, Job Queue retries/DLQ, Observability, WS scoping/resync & System Health."""
from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.cache import ScopedTTLCache
from backend.app.job_queue import BackgroundJobQueue


def test_scoped_cache_tenant_isolation_and_invalidation():
    cache = ScopedTTLCache(max_entries=10, default_ttl_sec=30.0)
    v1 = cache.get_or_load("venue_cfg", "venue-1", "density", lambda: {"limit": 3.5})
    v2 = cache.get_or_load("venue_cfg", "venue-2", "density", lambda: {"limit": 5.0})
    assert v1["limit"] == 3.5
    assert v2["limit"] == 5.0

    # Invalidating venue-1 does not clear venue-2
    cache.invalidate_namespace("venue_cfg", "venue-1")
    assert cache.get(cache.make_key("venue_cfg", "venue-1", "density"), "venue_cfg", "venue-1") is None
    assert cache.get(cache.make_key("venue_cfg", "venue-2", "density"), "venue_cfg", "venue-2")["limit"] == 5.0


def test_background_job_queue_idempotency_retry_and_dead_letter():
    q = BackgroundJobQueue(max_workers=1, max_queue=10)
    calls = {"ok": 0, "fail": 0}

    def ok_job():
        calls["ok"] += 1

    def flaky_fail():
        calls["fail"] += 1
        raise RuntimeError("Provider down")

    j1 = q.submit("notify", ok_job, idempotency_key="dedup-1")
    j2 = q.submit("notify", ok_job, idempotency_key="dedup-1")
    assert j1.id == j2.id

    q.submit("notify", flaky_fail, idempotency_key="fail-1", max_retries=1)
    time.sleep(0.25)
    st = q.stats()
    assert calls["ok"] == 1
    assert calls["fail"] == 2
    assert st["dead_letter_count"] == 1


def test_observability_health_ws_venue_scoping_and_worker_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_p5.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-phase5-key-32bytes!")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.app import db as db_mod
    from backend.app.config import get_settings

    get_settings.cache_clear()
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = eng
    db_mod.SessionLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app
    from backend.app.models import AdminAccount
    from backend.app.security import create_token, hash_password

    app = create_app()
    with TestClient(app) as tc:
        tok = tc.post("/api/v1/auth/setup", json={"username": "ops_p5", "password": "strong-password-123"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}

        # Correlation ID header & Phase 5 health metrics
        res = tc.get("/api/v1/health", headers=h)
        assert res.status_code == 200
        assert "X-Request-ID" in res.headers
        body = res.json()
        assert "api_metrics" in body
        assert "cache" in body
        assert "job_queue" in body
        assert "websocket" in body
        assert body["db"] == "up"

        # Worker restart 404 on unknown camera
        assert tc.post("/api/v1/workers/missing-cam/restart", headers=h).status_code == 404

        # WebSocket resync & seq versioning
        with tc.websocket_connect(f"/ws/live?token={tok}&last_seq=5") as ws:
            msg = ws.receive_json()
            assert msg["seq"] == 6
            assert msg["event_version"] == 2
            assert msg["resync"] is True

        # Cross-venue WebSocket connection must be rejected (1008)
        with db_mod.SessionLocal() as db:
            db.add(AdminAccount(username="va_only", password_hash=hash_password("Pass123!"), role="venue_admin", venue_id="venue-1"))
            db.commit()
        va_tok = create_token("va_only", "access", 600)
        with pytest.raises(Exception):
            with tc.websocket_connect(f"/ws/live?token={va_tok}&venue_id=venue-2") as ws:
                ws.receive_json()

    eng.dispose()
    get_settings.cache_clear()
