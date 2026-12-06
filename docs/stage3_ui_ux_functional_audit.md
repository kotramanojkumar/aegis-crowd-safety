# CROWDGUARD AI — STAGE 3: COMPLETE UI/UX AND FUNCTIONAL AUDIT

**Audit Mode:** Strict Read-Only Inspection (No source edits, no DB mutations, no test user creation)  
**Target:** `c:\Users\manoj\Desktop\HACKATHON\frontend\src\` & `backend\app\routes_*.py`  
**Runtime Target:** `http://localhost:8080` (verified on public routes `/`, `/responder`, `/debug`, `/connect`)

---

## 1. Executive Summary
CrowdGuard AI provides a broad, feature-rich command-centre and responder interface across 13 Control Room tabs plus 4 standalone routes (`/`, `/responder`, `/debug`, `/connect`, `/respond/:token`). Backend API coverage is strong—nearly every frontend `fetch()` and WebSocket endpoint maps to an existing FastAPI route. However, the audit uncovered **2 Critical**, **10 High**, **18+ Medium**, and **8+ Low** UI/UX, functional, accessibility, and performance issues:

- **Critical Defects:**
  1. `ZonesPanel.tsx` crashes React on FastAPI `422` validation errors (`data.detail` array passed directly to `<p>{msg}</p>`) and permits invalid `0` defaults that trigger `422`.
  2. `PhoneConnect.tsx` session countdown runs `setInterval(..., 115)` instead of `1000`ms, terminating mobile streaming after ~3.4 minutes instead of 30 minutes.
- **High-Impact Gaps:**
  - `activeVenueId` in `App.tsx` is disconnected from 12 of 13 Control Room tabs.
  - `OverviewPanel.tsx` "Refresh density ranking" button does not refresh `live` WebSocket data, and `live === null` displays a misleading `100%` safety score and static `"3s WS"` green badge.
  - `RespondersPanel.tsx` declares `skillFilter`, `phone`, and `telegram_chat_id` state wired to API calls without corresponding UI inputs/selects.
  - `CameraWall.tsx` and `AlertsPanel.tsx` retain legacy `<img src="/api/v1/media/...">` consumers for `snapshot_key`, which is now permanently `""` / HTTP `410 Gone` under Stage 2.1 privacy enforcement.
  - `ZonesPanel.tsx` SVG drawing overlay misaligns `[0..1]` coordinates when `<img className="object-contain">` letterboxes non-16:9 streams.
  - `DebugPage.tsx` (`/debug`) is publicly accessible without authentication.
  - `LandingPage.tsx` displays stale hardcoded `"33/33 Passing Pytest Cases"` (actual suite: 79 tests).

**Verification Boundary:** Public routes (`/`, `/responder`, `/debug`, `/connect`) were verified live in headless Chromium at `1440x900` and `390x844` with zero mutations. Authenticated Control Room tabs were audited by full source-code and backend-contract inspection and are marked accordingly where live authenticated UI interaction was not executed.

---

## 2. Functional Classification Legend
1. **Fully functional and verified** — Verified live in browser/runtime and matches backend contract.
2. **Partially functional** — Wired to valid backend route, but has validation, error-handling, offline, or state-sync bugs (or verified by source only).
3. **UI-only / mock data** — Local ephemeral state only or hardcoded/stale indicator.
4. **Disconnected from backend** — Control/prop/state exists without meaningful backend or data effect.
5. **Broken or producing errors** — Logic bug, crash risk, or policy-blocked (`410`) endpoint consumer.
6. **Unable to verify** — Authenticated runtime UI not exercised under read-only constraints.

---

## 3. Complete Page-by-Page Audit

| Page / Route | Component | Overall Status | Key Findings |
| :--- | :--- | :--- | :--- |
| **Landing Page** (`/`) | `LandingPage.tsx` | **Partially functional [2/3]** (Live verified) | Loads HTTP 200, 0 console errors, 0 overflow (desktop & mobile). Stale `"33/33 Passing Pytest Cases"` (`L460`); mega-menu & FAQ lack `aria-expanded`. |
| **Shell & Navigation** | `App.tsx` | **Partially functional [2/4]** (Source verified) | Collapsible sidebar + MagnificationDock + header. `activeVenueId` (`L111,640-661`) is only passed to `OrgsVenuesPanel`, leaving 12 tabs unscoped. |
| **Control Room / Overview** | `OverviewPanel.tsx` | **Partially functional [2/3/4]** (Source verified) | Refresh button (`L318-324`) does not refresh `live` density ranking; `live === null` shows `100%` safe & static `"3s WS"` badge (`L60-76,96-99`); silent `.catch(() => {})`. |
| **Live Monitoring / Camera Wall** | `CameraWall.tsx` | **Partially functional [2/3/5]** (Source verified) | `maxThreshold` (`L47`) is ephemeral & resets `wasOverRef` on tab switch, re-firing overcrowding alerts; `snapshot_key` `<img>` (`L441`) is policy-blocked (`410`); icon buttons lack `aria-label`. |
| **Groups & Venues** | `GroupsPanel.tsx` | **Partially functional [2]** (Source verified) | Zero `try/catch` or `!res.ok` error display across 8 fetchers; missing loading/empty states; icon buttons (`ArrowUp`, `ArrowDown`, `Trash2`) lack `aria-label`; modal lacks `role="dialog"`. |
| **Zones & Tripwires / Counting** | `ZonesPanel.tsx` | **Broken / Caveated [2/5]** (Source verified) | **Critical:** `422` `data.detail` array crashes React in `<p>{msg}</p>` (`L142,352`); `0` defaults violate `ZoneCreate`; `object-contain` video vs `preserveAspectRatio="none"` SVG misaligns coordinates. |
| **ATZRI Risk Intelligence** | `ATZRIPanel.tsx` | **Partially functional [2/3]** (Source verified) | `useEffect` (`L48-50`) depends only on `[token, zones.length]`, so predictions/anomalies go stale; no error/loading UI on `Confirm`/`Dismiss`. |
| **Alerts** | `AlertsPanel.tsx` | **Partially functional [2/5]** (Source verified) | Zero error handling; lacks status/severity/search/pagination UI despite backend support; missing 4 backend rule types (`fall`, `fight`, `abandoned_object`, `fire_smoke`); legacy `snapshot_key` `<img>` (`L255`). |
| **Incident Management** | `IncidentsPanel.tsx`, `IncidentPlaybookDrawer.tsx`, `IncidentDispatchDrawer.tsx` | **Partially functional [2]** (Source verified) | Full lifecycle/notes/PDF/drawers wired. Missing `try/catch` & loading/empty states on refresh/PDF; list view row (`L537`) is a non-button clickable `<div>`; `escalate` sends extra `upgrade_severity`. |
| **Playbooks** | `PlaybooksPanel.tsx` | **Partially functional [2]** (Source verified) | CRUD/versioning/analytics/activate wired. `refresh()` lacks `try/catch` and loading/empty state; icon-only buttons (`Trash2`, `Edit3`, `Power`) lack `aria-label`. |
| **Responder Management** | `RespondersPanel.tsx` | **Partially functional [2/4]** (Source verified) | `skillFilter` (`L113`), `phone` (`L122`), and `tg` (`L124`) have no UI controls; `Delete` (`L528`) has no `aria-label`, `title`, or confirmation; `window.prompt` (`L275`) for rejection reason. |
| **Responder PWA** (`/responder`) & Token Page (`/respond/:token`) | `ResponderPwaApp.tsx`, `ResponderPage.tsx` | **Partially functional [2/3]** (Login verified live; auth source verified) | Login shell verified live on mobile (`390x844`, 0 overflow). In-app `loadAssignmentDetail()` (`L169`) exits early when `!navigator.onLine` instead of using cached list item; silent errors on `!res.ok`. |
| **Organizations & Venues** | `OrgsVenuesPanel.tsx` | **Partially functional [2]** (Source verified) | Orgs, venue compare, RBAC roles, invite, and audit wired; `refresh()` lacks `try/catch` & loading/empty states; form controls lack `aria-label`. |
| **Analytics & Reports** | `AnalyticsPanel.tsx` | **Partially functional [2]** (Source verified) | Optimistic `changeEventMode` (`L66-73`) doesn't revert on `!res.ok`; `downloadExport` fails silently; SVG heatmap lacks empty state and clips right-edge labels (`L163`). |
| **System Health** | `SystemHealthPanel.tsx` | **Partially functional [2/3]** (Source verified) | `5s` poll runs even when `document.hidden` is true with no overlap guard; `restartWorker` lacks error UI & per-row disabled state. |
| **Settings & Account** | `AccountPanel.tsx` | **Partially functional [2]** (Source verified) | Profile, TOTP, and user management wired; `loadAll()` fails silently on `!uRes.ok`; TOTP/role controls lack `aria-label`/`htmlFor`. |
| **Pipeline Debug** (`/debug`) | `DebugPage.tsx` | **Partially functional [2]** (Live verified) | **High:** Publicly accessible without auth; WS has no auto-reconnect. |
| **Phone Camera Connect** (`/connect`) | `PhoneConnect.tsx` | **Broken [5]** (Shell verified live; streaming source verified) | **Critical:** `setInterval(..., 115)` (`L142`) runs 8.7x too fast (~3.4 min timeout vs 30 min); `watchPosition` (`L114`) never calls `clearWatch`; footer text touches at 390px. |

---

## 4. Prioritized UI/UX & Functional Issues

### Critical
1. **React Crash & 422 Mismatch in Zone Creation** — `ZonesPanel.tsx:119-142, 352` vs `routes_zones.py:25-27`: Default `0` values fail `ZoneCreate` (`area_sqm > 0.1`, `max_occupancy >= 1`, `density_limit > 0.05`), and `setMsg(data.detail)` passes an array of objects into JSX `<p>{msg}</p>`. **Fix:** Align client min/default values and stringify Pydantic error arrays before `setMsg`.
2. **Mobile Streaming Session Timer Runs ~8.7x Too Fast** — `PhoneConnect.tsx:142-167`: `setInterval(..., 115)` decrements `remainingSec = 1800` every 115ms instead of 1000ms. **Fix:** Change interval to `1000`ms.

### High
3. **Active Venue Selector Disconnected from 12 Tabs** — `App.tsx:111, 640-661, 709-743`: `activeVenueId` is only passed to `OrgsVenuesPanel`. **Fix:** Pass `activeVenueId` (or trigger a venue-switch context refresh) to all venue-scoped panels.
4. **Disconnected Refresh & Misleading `100%` / `"3s WS"` Fallback** — `OverviewPanel.tsx:60-76, 96-99, 318-324`: Refresh button doesn't refresh `live`, and `live === null` displays `100%` safe and static green `"3s WS"`. **Fix:** Show `"Awaiting telemetry"` when `live === null`, track real WS `readyState`, and wire refresh to `/api/v1/analytics/live`.
5. **Disconnected `skillFilter`, `phone`, `telegram_chat_id` & Unconfirmed Delete** — `RespondersPanel.tsx:113, 122, 124, 528`: Add UI controls for `skillFilter`, `phone`, and `tg`; add confirmation dialog and `aria-label` to Delete.
6. **Legacy Policy-Blocked Snapshot `<img>` Elements** — `CameraWall.tsx:441-447`, `AlertsPanel.tsx:255-261`: Remove dead `snapshot_key` `<img>` tags (backend always sets `""` and returns `410 Gone`).
7. **Zone/Tripwire SVG Coordinate Misalignment** — `ZonesPanel.tsx:235-274`: `<img className="object-contain">` letterboxes while `<svg preserveAspectRatio="none">` stretches. **Fix:** Match aspect-ratio container to the video frame and render saved zones/tripwires on the SVG.
8. **Stale Predictive Intelligence** — `ATZRIPanel.tsx:48-50`: Refresh `/api/v1/ai/zones/intelligence` periodically or on `live` updates, not just `zones.length`.
9. **Geolocation `watchPosition` Leak** — `PhoneConnect.tsx:114`: Store `watchId` and call `navigator.geolocation.clearWatch(watchId)` on stop/unmount.
10. **Stale Hardcoded Landing Metrics** — `LandingPage.tsx:458-485`: Update `"33/33 Passing Pytest Cases"` (now 79 tests) and `"7 ATZRI Risk Factors"` (7 camera + 1 env = 8).
11. **Public Unauthenticated `/debug` Route** — `App.tsx:82-84`, `DebugPage.tsx`: Gate `/debug` behind admin authentication or environment flag.
12. **Non-Button Clickable Row in Incidents List** — `IncidentsPanel.tsx:537-541`: Replace clickable `<div>` with `<button>` or add `role="button"`, `tabIndex={0}`, and keyboard handler.

### Medium & Low Summary
- **Silent Error Swallowing (Medium):** `OverviewPanel`, `CameraWall`, `GroupsPanel`, `ATZRIPanel`, `AlertsPanel`, `IncidentsPanel`, `IncidentPlaybookDrawer`, `IncidentDispatchDrawer`, `PlaybooksPanel`, `RespondersPanel`, `ResponderPwaApp`, `ResponderPage`, `OrgsVenuesPanel`, `AnalyticsPanel`, `SystemHealthPanel`, `AccountPanel` all have fetch paths lacking `try/catch` or `!res.ok` feedback.
- **Missing Empty / Loading / Pagination States (Medium):** `GroupsPanel`, `AlertsPanel` (no filter/search/pagination UI despite backend support), `IncidentsPanel` (no empty state or pagination), `PlaybooksPanel`, `RespondersPanel`, `OrgsVenuesPanel`, `AnalyticsPanel`.
- **Blocking `window.prompt` & Ephemeral Camera Threshold (Medium):** `RespondersPanel.tsx:275` uses `window.prompt`; `CameraWall.tsx:47` keeps `maxThreshold` client-side only and re-triggers alerts on tab mount.
- **Offline Assignment Detail Bug (Medium):** `ResponderPwaApp.tsx:169-179` returns early when offline instead of displaying cached list assignment data.
- **Accessibility Gaps (Medium/Low):** Missing `aria-label` on icon-only buttons (`CameraWall`, `GroupsPanel`, `ZonesPanel`, `AlertsPanel`, `PlaybooksPanel`, `RespondersPanel`, `ResponderPwaApp`), missing `htmlFor`/`aria-label` on form inputs, missing `aria-expanded` on `LandingPage` mega-menu/FAQ, missing `role="dialog"` on `GroupsPanel` modal.
- **Mobile Spacing & Overflow (Low):** `ZonesPanel.tsx:207` toolbar lacks `flex-wrap`; `ATZRIPanel.tsx:184` header lacks `flex-wrap`; `PhoneConnect.tsx` footer spans touch at 390px; `AnalyticsPanel.tsx:163` SVG text can clip near right edge.
- **Performance (Medium/Low):** `CameraWall`, `GroupsPanel`, `AlertsPanel`, and `SystemHealthPanel` run 3s–5s `setInterval` polling without `AbortController`, in-flight guards, or `document.hidden` pause checks.

---

## 5. Read-Only Browser Viewport Screenshots & Checks
Verified on `http://localhost:8080` (`d9f43820-7638-493d-a0ff-25391f09db45`, host-verified origin `http://localhost:8080`, 0 console errors, 0 failed network requests, 0 horizontal overflow):
- `/` Desktop (`1440x900`) & Mobile (`390x844`): HTTP 200, all images loaded, responsive collapse works.
- `/responder` Mobile (`390x844`): HTTP 200, `CrowdGuard Responder` login shell renders cleanly.
- `/debug` Desktop (`1440x900`): HTTP 200, public pipeline diagnostics visible (`WebSocket Connected` green).
- `/connect` Mobile (`390x844`): HTTP 200, `CrowdSafety Phone Camera` consent and preview shell render cleanly.
- Evidence screenshot path (host-verified): `C:/Users/manoj/.gemini/antigravity/brain/52a77d19-2177-48d3-91bb-cd84b297bd3f/browser_evidence/d9f43820-7638-493d-a0ff-25391f09db45/final_step_10.png`.

---

## 6. Prioritized Implementation Roadmap
1. **P0 (Immediate Fixes):** Fix `PhoneConnect.tsx` `115`ms timer & `clearWatch` leak; fix `ZonesPanel.tsx` `422` error-array React crash & numeric min bounds; gate `/debug` behind auth.
2. **P1 (Core Wiring & Accuracy):** Propagate `activeVenueId` across all Control Room tabs; fix `OverviewPanel.tsx` refresh button, offline `100%` fallback, and real WS status; remove legacy `snapshot_key` `<img>` tags; wire `skillFilter`/`phone`/`tg` in `RespondersPanel.tsx`; update `LandingPage.tsx` metrics.
3. **P2 (UX, Error Handling & Accessibility):** Add unified `try/catch` + `!res.ok` error banners, loading/empty states, `aria-label` / `<label>` / `role="dialog"` / `aria-expanded`, replace `window.prompt`, add alert/incident filtering & pagination, and fix `ZonesPanel` SVG aspect-ratio alignment.
4. **P3 (Performance):** Add `AbortController`, in-flight guards, and `document.hidden` pause to polling intervals; refresh `ATZRIPanel` predictions on live telemetry cadence.
