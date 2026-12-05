"""SQLAlchemy 2 database engine and session management."""
from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine():
    settings = get_settings()
    url = settings.database_url
    connect_args = {}
    if url.startswith("sqlite"):
        db_file = url.replace("sqlite:///", "", 1)
        if db_file and db_file != ":memory:":
            Path(db_file).parent.mkdir(parents=True, exist_ok=True)
        connect_args = {"check_same_thread": False}
    eng = create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)
    if url.startswith("sqlite"):
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_conn, _conn_rec):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA journal_mode=WAL")
            cur.execute("PRAGMA synchronous=NORMAL")
            cur.execute("PRAGMA busy_timeout=5000")
            cur.close()
    return eng


engine = _make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_sqlite_columns(target_engine) -> None:
    """Add new columns to existing SQLite tables if running without manual alembic upgrade."""
    if not str(target_engine.url).startswith("sqlite"):
        return
    with target_engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(cameras)")).fetchall()}
        if cols:
            if "group_id" not in cols:
                conn.execute(text("ALTER TABLE cameras ADD COLUMN group_id VARCHAR(36)"))
            if "max_limit" not in cols:
                conn.execute(text("ALTER TABLE cameras ADD COLUMN max_limit INTEGER DEFAULT 50"))
            if "warning_pct" not in cols:
                conn.execute(text("ALTER TABLE cameras ADD COLUMN warning_pct INTEGER DEFAULT 70"))
            if "critical_pct" not in cols:
                conn.execute(text("ALTER TABLE cameras ADD COLUMN critical_pct INTEGER DEFAULT 90"))

        admin_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(admin_account)")).fetchall()}
        if admin_cols:
            if "full_name" not in admin_cols:
                conn.execute(text("ALTER TABLE admin_account ADD COLUMN full_name VARCHAR(120) DEFAULT ''"))
            if "email" not in admin_cols:
                conn.execute(text("ALTER TABLE admin_account ADD COLUMN email VARCHAR(254) DEFAULT ''"))
            if "accepted_terms" not in admin_cols:
                conn.execute(text("ALTER TABLE admin_account ADD COLUMN accepted_terms BOOLEAN DEFAULT 0"))
            if "role" not in admin_cols:
                conn.execute(text("ALTER TABLE admin_account ADD COLUMN role VARCHAR(32) DEFAULT 'operator'"))
            if "is_active" not in admin_cols:
                conn.execute(text("ALTER TABLE admin_account ADD COLUMN is_active BOOLEAN DEFAULT 1"))
            if "organization_id" not in admin_cols:
                conn.execute(text("ALTER TABLE admin_account ADD COLUMN organization_id VARCHAR(36)"))
            if "venue_id" not in admin_cols:
                conn.execute(text("ALTER TABLE admin_account ADD COLUMN venue_id VARCHAR(36)"))

        venue_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(venues)")).fetchall()}
        if venue_cols:
            if "organization_id" not in venue_cols:
                conn.execute(text("ALTER TABLE venues ADD COLUMN organization_id VARCHAR(36)"))
            if "code" not in venue_cols:
                conn.execute(text("ALTER TABLE venues ADD COLUMN code VARCHAR(48) DEFAULT ''"))
            if "latitude" not in venue_cols:
                conn.execute(text("ALTER TABLE venues ADD COLUMN latitude FLOAT"))
            if "longitude" not in venue_cols:
                conn.execute(text("ALTER TABLE venues ADD COLUMN longitude FLOAT"))
            if "capacity" not in venue_cols:
                conn.execute(text("ALTER TABLE venues ADD COLUMN capacity INTEGER DEFAULT 500"))
            if "operating_status" not in venue_cols:
                conn.execute(text("ALTER TABLE venues ADD COLUMN operating_status VARCHAR(24) DEFAULT 'active'"))
            if "settings" not in venue_cols:
                conn.execute(text("ALTER TABLE venues ADD COLUMN settings JSON DEFAULT '{}'"))
            if "last_login_at" not in admin_cols:
                conn.execute(text("ALTER TABLE admin_account ADD COLUMN last_login_at DATETIME"))

        inc_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(incidents)")).fetchall()}
        if inc_cols:
            if "venue_id" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN venue_id VARCHAR(36)"))
            if "atzri_score" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN atzri_score FLOAT"))
            if "contributing_factors" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN contributing_factors JSON DEFAULT '[]'"))
            if "signal_confidence" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN signal_confidence FLOAT"))
            if "signal_freshness" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN signal_freshness VARCHAR(32) DEFAULT 'unknown'"))
            if "assigned_to" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN assigned_to VARCHAR(120) DEFAULT ''"))
            if "escalation_level" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN escalation_level INTEGER DEFAULT 0"))
            if "resolution_summary" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN resolution_summary TEXT DEFAULT ''"))
            if "version" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN version INTEGER DEFAULT 1"))
            if "updated_at" not in inc_cols:
                conn.execute(text("ALTER TABLE incidents ADD COLUMN updated_at DATETIME"))

        resp_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(responders)")).fetchall()}
        if resp_cols:
            if "role" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN role VARCHAR(32) DEFAULT 'responder'"))
            if "account_username" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN account_username VARCHAR(64) DEFAULT ''"))
            if "skills" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN skills JSON DEFAULT '[]'"))
            if "venue_id" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN venue_id VARCHAR(36)"))
            if "assigned_zones" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN assigned_zones JSON DEFAULT '[]'"))
            if "availability_status" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN availability_status VARCHAR(24) DEFAULT 'available'"))
            if "active_assignment_count" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN active_assignment_count INTEGER DEFAULT 0"))
            if "account_status" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN account_status VARCHAR(16) DEFAULT 'active'"))
            if "current_zone_id" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN current_zone_id VARCHAR(36)"))
            if "location_sharing_enabled" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN location_sharing_enabled BOOLEAN DEFAULT 0"))
            if "location_confidence" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN location_confidence VARCHAR(24) DEFAULT 'manual'"))
            if "location_updated_at" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN location_updated_at DATETIME"))
            if "created_at" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN created_at DATETIME"))
            if "updated_at" not in resp_cols:
                conn.execute(text("ALTER TABLE responders ADD COLUMN updated_at DATETIME"))
