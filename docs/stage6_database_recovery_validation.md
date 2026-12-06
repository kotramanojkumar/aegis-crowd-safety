# Stage 6.9 — Database, Migration & Recovery Validation Report

**Scope:** SQLAlchemy models vs Alembic migrations (`backend/alembic`), fresh initialization, SQLite WAL mode, and backup/restore integrity check.  
**Environment:** SQLAlchemy `2.1.9`, Alembic, SQLite 3 (temporary isolated DBs).

---

## 1. Findings (`stage6_sec_db_atzri_api.py`)
- **`alembic upgrade head` on fresh temp DB:** Executed cleanly (`d5e90a472ded -> e2e7d1256d0d`), creating `16` tables.
- **ORM vs Alembic Schema Drift (HIGH FINDING):**
  - `Base.metadata.create_all()` creates **`42` tables**, whereas `alembic upgrade head` creates only **`16` tables** (`26` tables missing from Alembic: `organizations`, `organization_memberships`, `venue_memberships`, `rbac_roles`, `rbac_permissions`, `rbac_role_permissions`, `user_role_assignments`, `user_invitations`, `dispatch_assignments`, `dispatch_audit_events`, `dispatch_status_events`, `response_playbooks`, `playbook_*`, `responder_*`, `team_venue_assignments`).
  - `4` existing tables (`admin_account`, `incidents`, `responders`, `venues`) are missing `39` total columns in Alembic migrations compared to `backend/app/models.py`.
- **SQLite WAL & Backup/Restore:** `PRAGMA journal_mode=WAL` verified (`wal`); `shutil.copy2` backup passed `PRAGMA integrity_check` (`ok`).
- **PostgreSQL:** **NOT TESTED** (no local PostgreSQL service running).

---

## 2. Verdict & Required Remediation
- **Verdict:** **PARTIAL** — Runtime SQLite initialization via `Base.metadata.create_all()` + SQLite column helpers works reliably, but `alembic upgrade head` is out of date and must be synced with a new migration revision before PostgreSQL or zero-downtime Alembic-only deployments.
