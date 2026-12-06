# Stage 3.7 — Final Resource-Level Authorization Remediation Report

## 1. Executive Summary

Stage 3.7 closed the four remaining resource-level Insecure Direct Object Reference (IDOR) gaps identified during Stage 3.6:

1. **Tripwire authorization** (`PATCH /api/v1/tripwires/{tripwire_id}`, `DELETE /api/v1/tripwires/{tripwire_id}`)
2. **Worker restart authorization** (`POST /api/v1/workers/{camera_id}/restart`)
3. **Group update & reorder authorization** (`PATCH /api/v1/groups/{group_id}`, `POST /api/v1/groups/reorder`)
4. **Mobile camera revocation authorization** (`POST /api/v1/mobile/{camera_id}/revoke`)

All 4 endpoint groups now enforce camera/venue ownership and RBAC permission checks prior to mutating state, backed by 10 positive/negative regression scenarios in `tests/backend/test_stage3_7_final_idor.py`.

---

## 2. Root Causes & Changes Implemented

### 2.1 Tripwire Authorization (`backend/app/routes_zones.py`)
- **Root Cause:** `update_tripwire` (`PATCH /api/v1/tripwires/{tripwire_id}`) and `delete_tripwire` (`DELETE /api/v1/tripwires/{tripwire_id}`) resolved the tripwire record without verifying that the authenticated admin had access to the parent camera's venue/organization.
- **Fix:** Added `assert_camera_access(db, admin, tw.camera_id)` to both `update_tripwire` and `delete_tripwire`.

### 2.2 Worker Restart Authorization (`backend/app/routes_system.py`)
- **Root Cause:** `controlled_worker_restart` (`POST /api/v1/workers/{camera_id}/restart`) did not enforce camera/venue ownership or `cameras.manage` permission scoped to the camera's venue.
- **Fix:** Updated `controlled_worker_restart` to resolve the target `Camera` and its `CameraGroup` `venue_id`, enforce `assert_camera_access(db, admin, camera_id)`, and enforce `require_permission(db, admin, "cameras.manage", venue_id=venue_id)`.

### 2.3 Group Update & Reorder Authorization (`backend/app/routes_groups.py`)
- **Root Cause:** `update_group` (`PATCH /api/v1/groups/{group_id}`) and `reorder_groups` (`POST /api/v1/groups/reorder`) did not consistently validate venue access across targeted group IDs, risking cross-venue group tampering and partial updates on mixed-venue `group_ids` arrays.
- **Fix:**
  - Updated `update_group` to enforce `assert_venue_access(db, admin, g.venue_id)`.
  - Updated `reorder_groups` to resolve and validate `assert_venue_access` on every `gid` in `body.group_ids` before mutating any `sort_order`.

### 2.4 Mobile Camera Revocation Authorization (`backend/app/routes_mobile.py`)
- **Root Cause:** `admin_revoke_mobile` (`POST /api/v1/mobile/{camera_id}/revoke`) lacked camera-level access and venue-scoped `cameras.manage` permission enforcement.
- **Fix:** Updated `admin_revoke_mobile` to enforce `assert_camera_access(db, admin, cam.id)` and `require_permission(db, admin, "cameras.manage", venue_id=venue_id)`.

---

## 3. Regression Tests Added

Created `tests/backend/test_stage3_7_final_idor.py` with 4 test functions covering 10 positive and negative authorization scenarios:

1. `test_1_to_3_tripwire_update_and_delete_authorization` — verifies authorized tripwire edit/delete succeeds while cross-venue `PATCH`/`DELETE` requests are rejected (`403`).
2. `test_4_and_5_worker_restart_authorization` — verifies authorized `POST /api/v1/workers/{camera_id}/restart` succeeds while cross-venue `venue_admin` and unprivileged `responder` (lacking `cameras.manage`) requests are rejected (`403`).
3. `test_6_to_8_group_update_and_mixed_reorder_authorization` — verifies authorized group update/reorder succeeds while cross-venue `PATCH` and mixed-venue `POST /api/v1/groups/reorder` requests are rejected (`403`) without partial `sort_order` mutation.
4. `test_9_and_10_mobile_camera_revocation_authorization` — verifies authorized `POST /api/v1/mobile/{camera_id}/revoke` succeeds while cross-venue `venue_admin` and unprivileged `responder` (lacking `cameras.manage`) requests are rejected (`403`).

---

## 4. Verification Results

- **Backend & System Regression Suite:**
  ```powershell
  $env:PYTHONPATH = "."; .\.venv\Scripts\python.exe -m pytest tests/backend tests/test_system.py -v
  ```
  Result: **`91 passed, 17 warnings in 107.21s (0:01:47)`** (including `test_stage3_3_security_isolation.py`, `test_stage3_5_rbac_idor.py`, `test_stage3_7_final_idor.py`, `test_privacy_zero_media.py`, and `tests/test_system.py`).

- **Frontend Build & Unit Tests:**
  ```powershell
  cd frontend; npm run build; if ($?) { npm test }
  ```
  Result:
  - `tsc -b && vite build`: built in `4.58s` (`dist/assets/index-DqwYa7Ck.js` 668.15 kB).
  - `vitest run`: `Test Files  1 passed (1)`, `Tests  2 passed (2)` (`7ms`).

---

## 5. Remaining Risks & Operational Notes

- **Running Local Server (`task-3409`):** The local Uvicorn process on `http://localhost:8080` was started prior to Stage 3.5/3.7 backend edits and was not restarted during Stage 3.7. Restart it before performing any live HTTP/browser checks against Stage 3.5/3.7 guards.
- **Privacy & Deployment:** Zero-persistence camera privacy remains intact; no changes were deployed, pushed, or committed, and no production records were modified.
