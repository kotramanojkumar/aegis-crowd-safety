# CROWDGUARD AI — STAGE 3.4: INDEPENDENT SECURITY, RBAC & MULTI-VENUE REGRESSION AUDIT

**Audit Mode:** Strict Read-Only Independent Audit (No source code edits, no DB mutations, no deletions)  
**Evidence Baseline:** Direct source inspection (`backend/app/*.py`, `frontend/src/*.tsx`, `vision/*.py`) + Stage 3.3 verified test suite (`83 passed` pytest, `2 passed` Vitest, `tsc -b && vite build` passed)

---

## 1. Executive Summary
Stage 3.3 closed major gaps in list/telemetry multi-venue filtering (`get_live_telemetry`, `list_cameras`, `list_zones`, `list_tripwires`, `list_alerts`, `WS /ws/live`), added explicit role/permission checks on `/debug`, `/api/v1/debug/pipeline`, and `/ws/debug`, and implemented Zone editing (`PATCH /api/v1/zones/{id}`).  

However, an independent adversarial audit identified **2 High** RBAC/privilege-escalation vulnerabilities in user-management & diagnostic scope, **5 High/Medium** single-resource IDOR & analytics sub-route isolation gaps, and **2 Medium** WebSocket/venue-enforcement nuances. **Final recommendation: Conditional Acceptance after fixing the High-severity RBAC/IDOR gaps below.**

---

## 2. RBAC Security Findings
Inspected `backend/app/rbac.py`, `backend/app/routes_auth.py`, and `backend/app/routes_ws.py`:

| Check | Status | Evidence & Finding |
| :--- | :--- | :--- |
| AuthN vs AuthZ separation | **PASS** (for `/debug`) | `get_current_admin` (`routes_auth.py:62-72`) performs authentication + `is_active` check; `require_diagnostic_admin` (`routes_auth.py:78-91`) enforces `role in {"super_admin", "org_admin", "venue_admin"}` + `system.health.read`. |
| Diagnostic scope for `venue_admin` | **HIGH (FAIL)** | `ADMIN_DIAGNOSTIC_ROLES` includes `"venue_admin"` (`routes_auth.py:76`), and `get_pipeline_debug_status(db)` (`vision_bridge.py:160-230`) is **system-wide** (returns all cameras, USB status, global WS counts, and global `pairing_diagnostics.qr_url`). A single-venue `venue_admin` can view platform-wide diagnostics and pairing URLs from other venues. |
| User Listing (`GET /api/v1/auth/users`) | **HIGH (FAIL)** | `list_users` (`routes_auth.py:370-376`) only depends on `get_current_admin` with **no** role or `users.read` permission check—any authenticated `viewer`, `operator`, or `responder` can enumerate all accounts. |
| Role Escalation (`PATCH /api/v1/auth/users/{user_id}`) | **CRITICAL / HIGH (FAIL)** | `update_user_role` (`routes_auth.py:379-409`) allows a `venue_admin` to modify **any** user across organizations/venues and assign `role="super_admin"` (privilege escalation). |
| Inactive/revoked accounts | **PASS** | `get_current_admin` (`routes_auth.py:70`) and `/ws/live` / `/ws/debug` reject `is_active=False` accounts (`401` / WS `1008`). |

---

## 3. Multi-Venue Isolation Findings
| Resource / Endpoint | Isolation Status | Evidence |
| :--- | :--- | :--- |
| `get_live_telemetry` / `/api/v1/analytics/live` / `WS /ws/live` | **PASS** | Uses `resolve_scoped_camera_ids(db, admin, eff_venue)` (`vision_bridge.py:446`, `routes_ws.py:33,80`), verified in `test_p0_1`. |
| `GET /api/v1/cameras`, `/zones`, `/tripwires`, `/alerts` | **PASS** | Enforces `resolve_scoped_camera_ids` (`403` on unauthorized `venue_id`), verified in `test_p0_1`. |
| `GET /api/v1/venue/overview`, `/groups`, `/ai/zones/intelligence`, `/analytics/overview` | **PASS** | Enforces `assert_venue_access` / `resolve_scoped_camera_ids`. |
| **Single-Resource Camera Routes** (`PATCH/DELETE /{camera_id}`, `POST /{camera_id}/test`, `GET /{camera_id}/stream`) | **HIGH (IDOR)** | `routes_cameras.py:175-228, 236+` do **not** call `assert_camera_access(db, admin, camera_id)`—a venue-scoped user who knows another venue's `camera_id` can update, delete, test, or stream it. |
| **Single-Resource Alert/Rule Routes** (`ack`, `false-alarm`, `convert-incident`, `DELETE /alerts`, `POST/PATCH/DELETE /rules`) | **HIGH (IDOR)** | `routes_alerts.py` mutations do **not** call `assert_camera_access` on the alert/rule's camera. |
| **Single-Resource Group Routes** (`GET /groups/{id}/dashboard`, `POST /groups/{id}/cameras`, `floor-plan`, `DELETE /groups/{id}`) | **HIGH (IDOR)** | `routes_groups.py` group-ID routes do **not** call `assert_venue_access(db, admin, g.venue_id)`. |
| **Analytics Sub-Routes & AI Verify** (`/analytics/heatmap`, `prediction`, `evacuation`, `/exports/{fmt}`, `POST /ai/anomalies/{zone_id}/verify`) | **MEDIUM (FAIL)** | `routes_analytics.py:56+` and `routes_ai.py:124+` do not filter by `resolve_scoped_camera_ids` / `assert_camera_access`. |
| **Incidents / Playbooks / Responders `_enforce_venue*`** | **MEDIUM (Caveat)** | `routes_incidents.py:90-93` checks `admin.venue_id` directly rather than `assert_venue_access` (misses `VenueMembership` multi-venue grants and allows `inc.venue_id is None`). |

---

## 4. WebSocket Security Findings
- **Handshake AuthN & AuthZ:** `/ws/live` (`routes_ws.py:40-69`), `/ws/debug` (`routes_ws.py:110-137`), and `/ws/mobile/{camera_id}/ingest` (`routes_mobile.py:235-250`) all authenticate tokens before `websocket.accept()` and close unauthorized connections with `1008`.
- **Venue Subscription Auth:** `/ws/live` validates `eff_venue` via `assert_venue_access` before accepting and scopes every telemetry push via `resolve_scoped_camera_ids`.
- **Disconnect Cleanup:** `record_ws_client(-1)` runs in `finally` (`routes_ws.py:106, 152`).
- **Mid-Session Token Expiry / Revocation (Medium):** `/ws/live` and `/ws/debug` validate token expiry and `is_active` at handshake only; an already-open WebSocket is not terminated when the 15-minute access token expires or an account is later deactivated.

---

## 5. Zone Editing & Privacy Regression Verification
- **Zone Editing (`ZonesPanel.tsx` + `PATCH /api/v1/zones/{id}`):** Verified in source (`startEditZone`, `cancelEditZone`, `saveZone`) and `test_p1_zone_patch_editing_preserves_polygon_and_tripwires` (**PASS**: updates `name`, `zone_type`, `area_sqm`, `max_occupancy`, `density_limit` while preserving `polygon_norm` and `tripwires`).
- **Privacy Regression:** Verified zero `cv2.imwrite`, zero `VideoWriter`, HTTP `410` on `/api/v1/cameras/upload` (no `SpooledTemporaryFile` or `Request.form`), HTTP `410` on `/api/v1/media/{snapshots,clips,uploads}`, buffer release on `stop()`, no face recognition/cross-camera tracking, and preserved floorplans/text/PDF attachments (`test_privacy_zero_media.py` **10/10 passed**).

---

## 6. Warning Analysis (17 Backend Warnings)
From the latest `pytest tests/backend tests/test_system.py -v` run (`83 passed, 17 warnings`):
1. **1× `StarletteDeprecationWarning`** (`test_auth_and_health.py::test_public_register_requires_name_email_and_terms`): `'HTTP_422_UNPROCESSABLE_ENTITY' is deprecated. Use 'HTTP_422_UNPROCESSABLE_CONTENT' instead.`
   - **Classification:** **Deprecation** (harmless framework status-constant deprecation in Starlette).
2. **16× `PyJWT InsecureKeyLengthWarning`** (8 encode + 8 decode across `test_cameras_and_vision.py` and `test_stage3_3_security_isolation.py`): `The HMAC key is 31 bytes long, which is below the minimum recommended length of 32 bytes for SHA256.`
   - **Classification:** **Test warning** (test fixtures set 31-byte `CS_JWT_SECRET` strings `"test-jwt-secret-milestone-2-key"` and `"test-jwt-secret-stage33-key-32b"`; production default in `config.py:30` uses 43-byte `secrets.token_urlsafe(32)`).

---

## 7. Prioritized Findings Summary
- **Critical/High:**
  1. `routes_auth.py:379-409`: `venue_admin` can promote any user to `super_admin` or edit users across venues.
  2. `routes_auth.py:370-376`: `GET /api/v1/auth/users` lacks `users.read` / admin role check.
  3. `routes_auth.py:76` & `vision_bridge.py:202-230`: `venue_admin` can access system-wide `/api/v1/debug/pipeline` and `/ws/debug` (including global `pairing_diagnostics.qr_url`).
  4. `routes_cameras.py`, `routes_alerts.py`, `routes_groups.py`: Single-resource `/{id}` mutations/streams lack `assert_camera_access` / `assert_venue_access` (IDOR).
- **Medium:**
  5. `routes_analytics.py` & `routes_ai.py`: `heatmap`, `prediction`, `evacuation`, `exports`, and `anomalies/{zone_id}/verify` lack venue/camera scoping.
  6. `routes_ws.py`: Long-lived `/ws/live` and `/ws/debug` sessions do not re-check token `exp` or `is_active` periodically after handshake.

---

## 8. Final Security Acceptance Recommendation
**CONDITIONAL ACCEPTANCE — REMEDIATE HIGH RBAC & IDOR GAPS BEFORE PRODUCTION.**  
Zero-persistence privacy, list/telemetry/WebSocket multi-venue isolation, and `/debug` unauthenticated/non-admin blocking are verified and passing (`83/83` backend+system tests, `2/2` Vitest, Vite build clean). Remediate the 4 High RBAC/IDOR findings (`auth/users` role escalation & listing, `venue_admin` diagnostic scope, and single-resource camera/alert/group IDOR checks) prior to multi-tenant production deployment.
