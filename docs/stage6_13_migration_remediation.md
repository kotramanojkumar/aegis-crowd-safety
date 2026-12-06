# Stage 6.13 — Blocker 1: Alembic Migration Remediation Report

**Scope:** Resolve schema drift between SQLAlchemy ORM models (`42` tables) and Alembic migrations (`16` tables at `e2e7d1256d0d`), verify fresh/upgrade/idempotency/startup paths, and document PostgreSQL status.  
**Environment:** Python 3.14.0, SQLAlchemy 2.1.9, Alembic, SQLite 3 (isolated temporary databases; production DB untouched).

---

## 1. Root Cause & Strategy
- **Finding:** `backend/alembic/versions/` ended at `e2e7d1256d0d_add_venues_and_groups.py` (`16` tables), while Stages 3–5 added `26` tables and `39` columns across `admin_account`, `incidents`, `responders`, and `venues` using `Base.metadata.create_all()` and `backend/app/db.py:ensure_sqlite_columns()`.
- **Fix Implemented:**
  1. Enabled SQLite batch DDL in `backend/alembic/env.py` (`render_as_batch=(connection.dialect.name == "sqlite")`).
  2. Created and reviewed `backend/alembic/versions/d3d18ff940f5_sync_stages_3_to_5_schema.py` revising `e2e7d1256d0d`:
     - Creates all `26` missing tables (`organizations`, `organization_memberships`, `venue_memberships`, `rbac_roles`, `rbac_permissions`, `rbac_role_permissions`, `user_role_assignments`, `user_invitations`, `dispatch_assignments`, `dispatch_audit_events`, `dispatch_status_events`, `response_playbooks`, `playbook_*`, `responder_*`, `team_venue_assignments`).
     - Adds all `39` missing columns to `admin_account`, `incidents`, `responders`, and `venues` using `batch_alter_table` with explicit `server_default` values so existing rows migrate without `NOT NULL` errors.
     - Names all new foreign keys (`fk_incidents_venue_id`, `fk_responders_venue_id`, `fk_venues_organization_id`) for clean SQLite batch mode and downgrade support.
  3. Added optional `CS_SKIP_CREATE_ALL=1` guard in `backend/app/main.py` (`lifespan`) so production Alembic-managed deployments can skip `create_all()` while preserving local dev/test convenience.

---

## 2. Verification Results (`tests/backend/test_stage6_13_migrations.py`)

| Test Case | Procedure | Actual Result | Verdict |
| :--- | :--- | :--- | :---: |
| **A. Fresh DB Schema Comparison** | `alembic upgrade head` on empty temp SQLite DB vs `Base.metadata.create_all()` | All `42` tables, all columns, all ORM indexes, and all foreign keys match `Base.metadata` 100% | **PASS** |
| **B. Existing-Schema Upgrade** | Upgrade to `e2e7d1256d0d`, insert representative rows in `admin_account`, `venues`, `responders`, `incidents`, then `alembic upgrade head` | All rows preserved with expected defaults (`operator`, `500`/`active`, `available`/`active`, `version=1`) | **PASS** |
| **C. Idempotency** | Re-run `alembic upgrade head` on already-upgraded DB | Clean no-op, zero errors | **PASS** |
| **D. App Startup without `create_all()`** | `CS_SKIP_CREATE_ALL=1` + `alembic upgrade head` + `TestClient(create_app())` `/healthz` | `200 OK` (`db: up`) | **PASS** |
| **E. PostgreSQL Runtime Migration** | No local/test PostgreSQL service available | Static SQLAlchemy/Alembic types compatible (`sa.JSON`, `sa.Text`, `sa.DateTime(timezone=True)`); runtime unverified | **NOT TESTED** |

---

## 3. Verdict
**PASS (SQLite verified; PostgreSQL runtime NOT TESTED)**.
