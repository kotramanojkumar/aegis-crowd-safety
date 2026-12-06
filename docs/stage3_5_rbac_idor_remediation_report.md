# CROWDGUARD AI — STAGE 3.5: COMPLETE RBAC, PRIVILEGE ESCALATION & IDOR REMEDIATION REPORT

**Constraint Compliance:** Zero-persistence camera privacy preserved; no commits, pushes, deployments, or data deletions performed.

---

## 1. Vulnerabilities Fixed & Root Causes

### P0-1 — User Management Privilege Escalation & Enumeration (`backend/app/rbac.py`, `backend/app/routes_auth.py`, `backend/app/routes_orgs_venues.py`)
- **Root Cause:** `GET /api/v1/auth/users` lacked permission checks (`Depends(get_current_admin)` only), `PATCH /api/v1/auth/users/{user_id}` allowed `venue_admin` to edit any user across organizations/venues and assign `super_admin` (including self-escalation), and `assign_user_role` / `invite_user` lacked cross-org target user checks.
- **Authorization Fix:** Added centralized helpers in `backend/app/rbac.py`:
  - `filter_visible_users(db, actor, users)`: Requires `users.read` and scopes results to `actor`'s authorized organization (`org_admin`) or venues (`venue_admin`), excluding higher-privilege accounts (`super_admin`, `org_admin`) outside scope.
  - `assert_user_management_access(db, actor, target, new_role=...)`: Requires `users.manage`, blocks self-role changes, restricts `super_admin` assignment/modification exclusively to `super_admin`, restricts `org_admin` assignment to `super_admin`/`org_admin`, enforces org/venue ownership on `target` **before** validating `new_role` against `DEFAULT_ROLE_PERMISSIONS` (preventing role-existence oracles).
  - Applied `assert_user_management_access` to `PATCH /api/v1/auth/users/{user_id}` and `POST /api/v1/rbac/assign`, and enforced org/venue/role bounds on `POST /api/v1/users/invite`.

### P0-2 — Diagnostic Information Isolation (`backend/app/routes_auth.py`, `backend/app/vision_bridge.py`)
- **Root Cause:** `ADMIN_DIAGNOSTIC_ROLES` included `venue_admin`, exposing platform-wide camera/USB/WebSocket status and global `pairing_diagnostics.qr_url` via `GET /api/v1/debug/pipeline` and `WS /ws/debug`.
- **Authorization Fix:** Restricted `ADMIN_DIAGNOSTIC_ROLES` to `{"super_admin"}` in `require_diagnostic_admin()` and `WS /ws/debug`, and parameterized `get_pipeline_debug_status(db, camera_ids=..., include_pairing=...)` so global pairing data is never exposed outside platform-admin scope.

### P0-3 — Single-Resource Cross-Venue IDOR Protection (`backend/app/routes_cameras.py`, `backend/app/routes_alerts.py`, `backend/app/routes_groups.py`)
- **Root Cause:** Single-resource `/{id}` endpoints did not verify ownership of the resolved `Camera`, `Alert`, `AlertRule`, or `CameraGroup`.
- **Authorization Fix:**
  - **Cameras (`routes_cameras.py`):** Enforced `assert_camera_access(db, admin, camera_id)` on `PATCH /{camera_id}` (plus `assert_venue_access` on target `group_id`), `DELETE /{camera_id}`, `POST /{camera_id}/test`, and `GET /{camera_id}/stream` (including `is_active` check).
  - **Alerts & Rules (`routes_alerts.py`):** Enforced `assert_camera_access` on `POST /rules`, `PATCH /rules/{id}`, `DELETE /rules/{id}`, `POST /alerts/{id}/ack`, `/false-alarm`, `/convert-incident`; scoped `DELETE /alerts` by `resolve_scoped_camera_ids`; and enforced `assert_venue_access` on `GET /api/v1/media/floorplans/...`.
  - **Groups (`routes_groups.py`):** Enforced `assert_venue_access(db, admin, g.venue_id)` on `DELETE /groups/{id}`, `POST /groups/{id}/cameras` (plus `assert_camera_access` per `camera_id`), `POST /groups/{id}/floor-plan`, and `GET /groups/{id}/dashboard`.

### P1-4 — Analytics & AI Resource Authorization (`backend/app/routes_analytics.py`, `backend/app/routes_ai.py`, `frontend/src/AnalyticsPanel.tsx`)
- **Fix:** Added `venue_id` + `resolve_scoped_camera_ids` / `get_authorized_venue_ids` / `assert_venue_access` scoping to `/analytics/heatmap`, `/analytics/prediction`, `/analytics/evacuation`, and `/exports/{fmt}` (CSV/PDF); added `assert_camera_access` to `POST /ai/anomalies/{zone_id}/verify`; and updated `AnalyticsPanel.tsx` to pass `activeVenueId` to all analytics and export requests.

### P1-5 — WebSocket Authorization Hardening (`backend/app/routes_ws.py`)
- **Fix:** Re-validates `decode_token(token, "access")`, fresh `AdminAccount.is_active`, venue access (`/ws/live`), and `ADMIN_DIAGNOSTIC_ROLES` + `"system.health.read"` (`/ws/debug`) inside every push iteration, closing revoked or expired connections with `code=1008`.

---

## 2. Files Changed
- `backend/app/rbac.py`
- `backend/app/routes_auth.py`
- `backend/app/routes_orgs_venues.py`
- `backend/app/vision_bridge.py`
- `backend/app/routes_cameras.py`
- `backend/app/routes_alerts.py`
- `backend/app/routes_groups.py`
- `backend/app/routes_analytics.py`
- `backend/app/routes_ai.py`
- `backend/app/routes_ws.py`
- `frontend/src/AnalyticsPanel.tsx`
- `tests/backend/test_auth_and_health.py` (updated assertion for `operator` `GET /auth/users` -> `403`)
- `tests/backend/test_stage3_5_rbac_idor.py` (new, covering all 15 required security tests)

---

## 3. Verification Results
- **Backend + System Suite (`$env:PYTHONPATH = "."; .\.venv\Scripts\python.exe -m pytest tests/backend tests/test_system.py -v`):**
  - **`87 passed`**, `0 failed`, `17 warnings` in `96.83s`.
  - Includes all 4 test functions (scenarios 1–15) in `tests/backend/test_stage3_5_rbac_idor.py`, all Stage 3.3 multi-venue/zone tests, all 10 privacy tests (`test_privacy_zero_media.py`), and all system integration tests (`tests/test_system.py`).
- **Frontend Build (`cd frontend; npm run build`):**
  - **Passed** (`tsc -b && vite build`) in `5.60s`.
- **Frontend Vitest (`cd frontend; npm test`):**
  - **`2 passed`**, `0 failed` (`frontend/src/stage3_1.test.ts`).

---

## 4. Remaining Security Risks & Unverified Behavior
- **Live Uvicorn Restart Required:** Restart the local Uvicorn daemon (`task-3409`) before testing Stage 3.5 protections against `http://localhost:8080`.
- **Legacy `routes_incidents.py`, `routes_playbooks.py`, `routes_responders.py`:** Those modules already use `_enforce_venue*` checks against `admin.venue_id` (existing tests pass), though multi-venue `VenueMembership` inheritance uses `assert_venue_access` in `rbac.py` rather than `_enforce_venue*`.
- **Live Browser Interactive QA:** Multi-user browser click-through was not run on the live DB to preserve existing records; all 15 security scenarios were verified via FastAPI `TestClient` + WebSocket integration tests.
