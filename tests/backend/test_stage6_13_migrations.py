"""Stage 6.13: Alembic migration completeness, existing-data upgrade, and idempotency tests."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text


def _alembic_cfg() -> Config:
    cfg = Config("backend/alembic.ini")
    cfg.set_main_option("script_location", "backend/alembic")
    return cfg


def test_alembic_fresh_db_matches_orm_metadata(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_alembic = tmp_path / "fresh_alembic.sqlite3"
    db_orm = tmp_path / "fresh_orm.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_alembic.as_posix()}")

    from backend.app.config import get_settings
    from backend.app.models import Base

    get_settings.cache_clear()
    command.upgrade(_alembic_cfg(), "head")

    eng_al = create_engine(f"sqlite:///{db_alembic.as_posix()}")
    eng_orm = create_engine(f"sqlite:///{db_orm.as_posix()}")
    Base.metadata.create_all(bind=eng_orm)

    insp_al = inspect(eng_al)
    insp_orm = inspect(eng_orm)

    al_tables = set(insp_al.get_table_names()) - {"alembic_version"}
    orm_tables = set(insp_orm.get_table_names())
    assert al_tables == orm_tables

    for tbl in sorted(orm_tables):
        al_cols = {c["name"] for c in insp_al.get_columns(tbl)}
        orm_cols = {c["name"] for c in insp_orm.get_columns(tbl)}
        assert al_cols == orm_cols, f"Column mismatch on {tbl}: {al_cols ^ orm_cols}"

        al_idx = {i["name"] for i in insp_al.get_indexes(tbl)}
        orm_idx = {i["name"] for i in insp_orm.get_indexes(tbl)}
        assert orm_idx.issubset(al_idx), f"Missing indexes on {tbl}: {orm_idx - al_idx}"

        al_fks = {(tuple(f["constrained_columns"]), f["referred_table"], tuple(f["referred_columns"])) for f in insp_al.get_foreign_keys(tbl)}
        orm_fks = {(tuple(f["constrained_columns"]), f["referred_table"], tuple(f["referred_columns"])) for f in insp_orm.get_foreign_keys(tbl)}
        assert orm_fks.issubset(al_fks), f"Missing FKs on {tbl}: {orm_fks - al_fks}"

    # Idempotency check
    command.upgrade(_alembic_cfg(), "head")
    eng_al.dispose()
    eng_orm.dispose()


def test_alembic_existing_schema_upgrade_preserves_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "existing_upgrade.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")

    from backend.app.config import get_settings

    get_settings.cache_clear()
    cfg = _alembic_cfg()
    command.upgrade(cfg, "e2e7d1256d0d")

    eng = create_engine(f"sqlite:///{db_path.as_posix()}")
    now = datetime.now(timezone.utc).isoformat()
    with eng.begin() as conn:
        conn.execute(
            text("INSERT INTO admin_account (id, username, password_hash, totp_secret_enc, totp_enabled, created_at) VALUES (:id, :u, :p, '', 0, :ts)"),
            {"id": "adm-1", "u": "legacy_admin", "p": "hash", "ts": now},
        )
        conn.execute(
            text("INSERT INTO venues (id, name, venue_type, address, created_at) VALUES (:id, :n, 'stadium', '1 Main St', :ts)"),
            {"id": "ven-1", "n": "Legacy Stadium", "ts": now},
        )
        conn.execute(
            text("INSERT INTO responders (id, name, team, phone, email, telegram_chat_id, available) VALUES (:id, :n, 'security', '555-0100', 'r@ex.com', '', 1)"),
            {"id": "resp-1", "n": "Officer One"},
        )
        conn.execute(
            text("INSERT INTO incidents (id, code, alert_id, title, incident_type, severity, status, summary, created_at) VALUES (:id, 'INC-001', NULL, 'Gate Surge', 'overcrowding', 'high', 'open', 'Legacy incident', :ts)"),
            {"id": "inc-1", "ts": now},
        )

    command.upgrade(cfg, "head")

    with eng.connect() as conn:
        adm = conn.execute(text("SELECT username, role, is_active FROM admin_account WHERE id='adm-1'")).fetchone()
        ven = conn.execute(text("SELECT name, capacity, operating_status FROM venues WHERE id='ven-1'")).fetchone()
        resp = conn.execute(text("SELECT name, availability_status, account_status FROM responders WHERE id='resp-1'")).fetchone()
        inc = conn.execute(text("SELECT title, escalation_level, version FROM incidents WHERE id='inc-1'")).fetchone()
        assert adm == ("legacy_admin", "operator", 1)
        assert ven == ("Legacy Stadium", 500, "active")
        assert resp == ("Officer One", "available", "active")
        assert inc == ("Gate Surge", 0, 1)

    eng.dispose()


def test_app_startup_without_create_all_on_alembic_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "alembic_only_startup.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "stage613-alembic-startup-secret-32b")
    monkeypatch.setenv("CS_SKIP_CREATE_ALL", "1")

    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker
    from backend.app.config import get_settings
    from backend.app import db as db_mod

    get_settings.cache_clear()
    command.upgrade(_alembic_cfg(), "head")

    test_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as client:
        r = client.get("/healthz")
        assert r.status_code == 200
        assert r.json()["db"] == "up"
    test_engine.dispose()
