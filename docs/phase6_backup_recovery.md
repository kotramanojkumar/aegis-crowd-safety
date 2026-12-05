# Phase 6: Backup and Disaster Recovery

## 1. Scope
Backups cover the relational SQLite/PostgreSQL database (incidents, playbooks, responders, RBAC, audit logs, aggregate snapshots). Prohibited video frames or snapshots are **never** included in database backups.

## 2. Backup & Integrity Verification (`backend/app/backup.py`)
- `create_verified_backup(source_db, backup_path)` uses `sqlite3.Connection.backup()` for a consistent online snapshot even under WAL writes, runs `PRAGMA integrity_check`, and records the SHA-256 digest and duration.
- `restore_verified_backup(backup_path, expected_sha256, target_db)` verifies the SHA-256 digest and `PRAGMA integrity_check` before restoring.

## 3. Access Control & Migration Rollback
- Store backup files outside `frontend/dist` and `CS_MEDIA_DIR` with OS-level owner-only permissions.
- Schema additions in `db.py` (`ensure_sqlite_columns`) are additive and backward-compatible; Alembic migrations support controlled downgrade when needed.
