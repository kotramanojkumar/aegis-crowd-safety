"""Stage 4.1 Phase 5: AI HTTPException 404, System Health WS/DB/GPU reporting, and fast /healthz tests."""
from __future__ import annotations

import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_phase5_ai_404_and_health_reporting(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s41_p5.sqlite3"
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
        from backend.app.models import AdminAccount
        from backend.app.security import create_token, hash_password

        with db_mod.SessionLocal() as db:
            db.add_all(
                [
                    AdminAccount(
                        id=str(uuid.uuid4()),
                        username="p5_admin",
                        password_hash=hash_password("Pass1234!"),
                        role="super_admin",
                        is_active=True,
                    ),
                    AdminAccount(
                        id=str(uuid.uuid4()),
                        username="p5_vadmin",
                        password_hash=hash_password("Pass1234!"),
                        role="venue_admin",
                        is_active=True,
                    ),
                ]
            )
            db.commit()

        headers = {"Authorization": f"Bearer {create_token('p5_admin', 'access', 3600)}"}
        v_headers = {"Authorization": f"Bearer {create_token('p5_vadmin', 'access', 3600)}"}

        # 1. verify_zone_anomaly on missing zone must return 404 (not NameError) for non-super_admin
        r_ai = client.post("/api/v1/ai/anomalies/nonexistent-zone/verify", json={"decision": "confirmed"}, headers=v_headers)
        assert r_ai.status_code == 404

        # 2. /api/v1/health reports real WS active_clients and DB status
        vb.record_ws_client(1)
        try:
            r_h = client.get("/api/v1/health", headers=headers)
            assert r_h.status_code == 200
            data = r_h.json()
            assert data["db"] == "up"
            assert isinstance(data["gpu_available"], bool)
            assert data["websocket"]["active_clients"] >= 1
        finally:
            vb.record_ws_client(-1)

        # 3. /healthz does not block for 1s on repeated calls
        client.get("/healthz")  # warm cache
        t0 = time.perf_counter()
        rz = client.get("/healthz")
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert rz.status_code == 200
        assert rz.json()["db"] == "up"
        assert elapsed_ms < 250.0
