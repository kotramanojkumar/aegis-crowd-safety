"""SQLAlchemy 2 database engine and session management."""
from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from sqlalchemy import create_engine, text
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
    return create_engine(url, connect_args=connect_args, pool_pre_ping=True, future=True)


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
            if "last_login_at" not in admin_cols:
                conn.execute(text("ALTER TABLE admin_account ADD COLUMN last_login_at DATETIME"))
