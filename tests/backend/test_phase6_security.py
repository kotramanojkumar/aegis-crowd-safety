"""Phase 6 tests: Token revocation, deactivation, security headers, payload limits, SQLi, monitoring & backup/restore."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.backup import create_verified_backup, restore_verified_backup


def test_security_hardening_revocation_headers_sqli_and_monitoring(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_p6.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-phase6-key-32bytes!")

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
        tok = tc.post("/api/v1/auth/setup", json={"username": "sec_admin", "password": "strong-password-123"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}

        # 1. Security headers present on API responses
        r = tc.get("/api/v1/health", headers=h)
        assert r.status_code == 200
        assert r.headers.get("X-Content-Type-Options") == "nosniff"
        assert r.headers.get("X-Frame-Options") == "DENY"
        assert r.headers.get("Cache-Control") == "no-store"

        # 2. SQL injection payload in search query is safely parameterized
        sqli = tc.get("/api/v1/incidents?q=' OR 1=1 --; DROP TABLE incidents;", headers=h)
        assert sqli.status_code == 200

        # 3. Oversized Content-Length rejected with 413
        big = tc.post("/api/v1/incidents", headers={**h, "Content-Length": str(20 * 1024 * 1024)}, json={"title": "x", "severity": "info"})
        assert big.status_code == 413

        # 4. Deactivated user token immediately rejected with 401
        with db_mod.SessionLocal() as db:
            db.add(AdminAccount(username="deact_u", password_hash=hash_password("Pass123!"), role="operator", is_active=False))
            db.commit()
        deact_tok = create_token("deact_u", "access", 600)
        assert tc.get("/api/v1/incidents", headers={"Authorization": f"Bearer {deact_tok}"}).status_code == 401

        # 5. Repeated 401 failures trigger SecurityMonitor alert
        for _ in range(5):
            tc.get("/api/v1/incidents")
        mon = tc.get("/api/v1/health", headers=h).json()["security_monitor"]
        assert mon["active_alerts"] >= 1

        # 6. Logout revokes bearer token jti immediately
        out = tc.post("/api/v1/auth/logout", headers=h)
        assert out.status_code == 200
        assert tc.get("/api/v1/incidents", headers=h).status_code == 401

    eng.dispose()
    get_settings.cache_clear()


def test_backup_integrity_and_restore(tmp_path: Path):
    src_db = tmp_path / "src.sqlite3"
    backup_db = tmp_path / "backups" / "snap.sqlite3"
    restored_db = tmp_path / "restored.sqlite3"

    import sqlite3
    conn = sqlite3.connect(str(src_db))
    conn.execute("CREATE TABLE t1 (id INTEGER PRIMARY KEY, val TEXT)")
    conn.execute("INSERT INTO t1 (val) VALUES ('crowdguard-ok')")
    conn.commit()
    conn.close()

    meta = create_verified_backup(src_db, backup_db)
    assert meta["integrity_ok"] is True
    assert meta["size_bytes"] > 0

    # Tampered hash must abort restore
    with pytest.raises(ValueError):
        restore_verified_backup(backup_db, "0" * 64, restored_db)

    res = restore_verified_backup(backup_db, meta["sha256"], restored_db)
    assert res["verified_sha256"] == meta["sha256"]
    r_conn = sqlite3.connect(str(restored_db))
    row = r_conn.execute("SELECT val FROM t1").fetchone()
    r_conn.close()
    assert row and row[0] == "crowdguard-ok"
