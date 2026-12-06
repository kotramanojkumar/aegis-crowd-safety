# CROWDGUARD AI — STAGE 3.1 REMEDIATION REPORT

**Implementation Scope:** Priority Bug Fixes, Security Remediation, and Functional Improvements from `docs/stage3_ui_ux_functional_audit.md`  
**Constraint Compliance:** Zero-persistence camera privacy preserved; no DB schema/account mutations; no commits, pushes, or deployments.

---

## 1. Summary of Issues Fixed

### Phase A — Critical Security & Functional Fixes
1. **Authenticated `/debug` Route & Endpoints (`backend/app/routes_ws.py`, `frontend/src/DebugPage.tsx`, `frontend/src/App.tsx`):**
   - **Root Cause:** `GET /api/v1/debug/pipeline` and `WS /ws/debug` lacked authentication dependencies, and `App.tsx` rendered `<DebugPage />` before checking `token`.
   - **Fix:** Added `Depends(get_current_admin)` to `/api/v1/debug/pipeline`, token + active-admin verification to `/ws/debug` (closing with `1008` if unauthorized), `Authorization` header / `?token=` in `DebugPage.tsx`, and gated `/debug` in `App.tsx` behind `token` (opening the login modal if visited unauthenticated).
2. **Zones `422` Validation & React Crash (`frontend/src/ZonesPanel.tsx`):**
   - **Root Cause:** `addZone` sent `0` defaults violating `ZoneCreate` (`area_sqm > 0.1`, `max_occupancy >= 1`, `density_limit > 0.05`), and `setMsg(data.detail)` passed FastAPI's `422` error array directly into JSX `<p>{msg}</p>`.
   - **Fix:** Added `formatApiError()` to safely stringify FastAPI error arrays, enforced valid min/default bounds matching `ZoneCreate`, and added `min` / `aria-label` attributes.
3. **PhoneConnect 30-Minute Countdown & Resource Cleanup (`frontend/src/PhoneConnect.tsx`):**
   - **Root Cause:** `remainingSec` (1800s) was decremented inside the 115ms frame-capture `setInterval` (terminating sessions in ~207s / 3.4 min instead of 30 min), and `navigator.geolocation.watchPosition` / WS reconnect timers were never cleared.
   - **Fix:** Separated the 1000ms `countdownRef` from the 115ms frame-capture `timerRef`, stored `watchIdRef` and `reconnectTimerRef`, and cleared all timers/watches in `stopStreaming()` and unmount cleanup.

### Phase B — High-Impact Improvements
4. **Active Venue Propagation & Live Telemetry Auth (`frontend/src/App.tsx`, `backend/app/routes_ws.py`):**
   - **Fix:** Passed `activeVenueId` into `/ws/live?venue_id=...` and `/api/v1/analytics/live?venue_id=...`, added `assert_venue_access` on `/api/v1/analytics/live`, and keyed Control Room tabs by `activeVenueId` so switching venues triggers clean re-fetches.
5. **Privacy-Safe Alert UI Cleanup (`frontend/src/CameraWall.tsx`, `frontend/src/AlertsPanel.tsx`):**
   - **Fix:** Replaced obsolete `<img src="/api/v1/media/${a.snapshot_key}...">` elements (which targeted `410 Gone` / empty paths) with `"Metadata only · Zero-media privacy"` badges.
6. **Zones & Tripwires Video/SVG Alignment (`frontend/src/ZonesPanel.tsx`):**
   - **Fix:** Matched the drawing container's `aspectRatio` dynamically to the loaded stream's `naturalWidth / naturalHeight` (`object-fill` + `preserveAspectRatio="none"` SVG) and overlaid saved camera zones (emerald polygons) and tripwires (amber dashed lines).
7. **ATZRI Predictive Intelligence Freshness (`frontend/src/ATZRIPanel.tsx`):**
   - **Fix:** Added `AbortController`, 5s visibility-aware polling, live occupancy dependency, `lastUpdatedAt` timestamp, and explicit error banner on failed requests.
8. **Overview Density Refresh & Honest WS Status (`frontend/src/OverviewPanel.tsx`):**
   - **Fix:** Wired "Refresh density ranking" to refresh `/api/v1/analytics/live` in addition to alerts/environment, replaced the static `"3s WS"` green dot with live `wsStatus` (`Live WS`, `WS Connecting`, `WS Offline`) + timestamp, and replaced the `100%` fallback when `live === null` with `--` / `Awaiting live telemetry...`.

### Phase C — Medium-Priority Improvements
9. **Responders Controls, Accessibility & Inline Reject (`frontend/src/RespondersPanel.tsx`):**
   - **Fix:** Added `phone` and `telegram_chat_id` inputs to the registration form, added `skillFilter` `<select>` to the directory filter bar, added `aria-label`s, replaced `window.prompt` with an inline rejection reason form, and added 2-step inline delete confirmation.
10. **Incidents Keyboard Accessibility & Empty State (`frontend/src/IncidentsPanel.tsx`):**
    - **Fix:** Converted clickable `<div>` rows in List view to `<button type="button">` with focus ring styling and added an empty state message.
11. **API Error Handling & Visibility-Aware Polling (`frontend/src/SystemHealthPanel.tsx`, `CameraWall.tsx`, `GroupsPanel.tsx`, `AlertsPanel.tsx`):**
    - **Fix:** Added `document.hidden` guards to 3s–5s polling intervals, added `AbortController` + error banner in `SystemHealthPanel.tsx`, and fixed `onClick={() => refresh()}` typing.
12. **Landing Page Claims (`frontend/src/LandingPage.tsx`):**
    - **Fix:** Updated stale `"33/33 Passing Pytest Cases"` to `"79 Automated Pytest Cases"` (and verified 80 backend+system cases post-edit) and `"7 ATZRI Risk Factors"` to `"7+1 ATZRI Risk Signals"`.

---

## 2. Files Changed
- `backend/app/routes_ws.py`
- `frontend/src/App.tsx`
- `frontend/src/DebugPage.tsx`
- `frontend/src/ZonesPanel.tsx`
- `frontend/src/PhoneConnect.tsx`
- `frontend/src/OverviewPanel.tsx`
- `frontend/src/CameraWall.tsx`
- `frontend/src/AlertsPanel.tsx`
- `frontend/src/ATZRIPanel.tsx`
- `frontend/src/RespondersPanel.tsx`
- `frontend/src/IncidentsPanel.tsx`
- `frontend/src/SystemHealthPanel.tsx`
- `frontend/src/LandingPage.tsx`
- `frontend/src/stage3_1.test.ts` (new)
- `tests/backend/test_security_checklist.py`
- `tests/backend/test_part1_sources.py`

---

## 3. Verification & Test Results
- **Backend + System Suite (`$env:PYTHONPATH = "."; .\.venv\Scripts\python.exe -m pytest tests/backend tests/test_system.py -v`):**
  - **`80 passed`**, `0 failed`, `8 warnings` in `106.42s`.
  - Includes `test_debug_pipeline_and_ws_require_admin_auth`, `test_mobile_qr_public_url_diagnostics_and_ws_ingest`, all 10 privacy tests in `test_privacy_zero_media.py`, all RBAC/multi-venue tests, and all camera/alert/incident/playbook/responder tests.
- **Frontend Build (`cd frontend; npm run build`):**
  - **Passed** (`tsc -b && vite build`) in `5.02s`.
- **Frontend Unit Tests (`cd frontend; npm test`):**
  - **`2 passed`**, `0 failed` (`frontend/src/stage3_1.test.ts` testing `formatApiError` and fake-timer 1000ms 30-minute countdown).

---

## 4. Remaining Issues & Known Limitations
- **Remaining Medium/Low Audit Items:** `GroupsPanel.tsx` modal `role="dialog"` ARIA attributes, `AlertsPanel.tsx` server-side filter/pagination controls and 4 extra rule types, `ResponderPwaApp.tsx` offline cached assignment detail fallback, and `LandingPage.tsx` mega-menu/FAQ `aria-expanded` remain deferred to a subsequent polish pass.
- **Runtime Scope:** All backend/frontend builds and unit tests passed after the final edit; live browser click-through of authenticated Control Room tabs was not re-run in this pass to avoid creating test user records in the local database.
- **Backend Venue Scoping Note:** `activeVenueId` is enforced on `/ws/live`, `/api/v1/analytics/live`, `/api/v1/incidents*`, `/api/v1/playbooks*`, and `/api/v1/responders*`; camera/zone/alert list endpoints remain scoped by the user's authorized venue role on the server.
