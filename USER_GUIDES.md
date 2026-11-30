# User Guides (Role-Based & Incident Workflow)

This guide provides operational instructions for all **5 RBAC roles** defined in [`backend/contracts.py`](./backend/contracts.py) (`Role` enum), the **5-state Incident Lifecycle**, and the **Responder PWA**.

> [!NOTE]
> **Development Seed Accounts (`backend/main.py`)**: When `AEGIS_ENV` is **not** `production`, `_ensure_dev_seed_users()` seeds 5 development usernames (`admin`, `supervisor`, `security`, `medical`, `volunteer`) with configurable `AEGIS_DEV_*_PASSWORD` environment variables (defaulting to `dev-*-pass` in local dev only). These are **not** production credentials; `AEGIS_ENV=production` disables dev user seeding completely.

---

## 1. Role-Based Guides

### 1.1 Administrator (`admin`)
**Primary Surface**: Operator Dashboard (`http://localhost:5173`) & REST API (`/api/v1/*`)
- **System Configuration & Health**: Verify `/health` status, manage `AEGIS_*` environment settings, and confirm `AEGIS_ENV=production` with a strong `AEGIS_JWT_SECRET` before any controlled deployment.
- **Zone & Camera Management**: Create and update spatial zones (`POST /api/v1/zones`, `PATCH /api/v1/zones/{zone_id}`) with types (`general`, `entry`, `exit`, `restricted`, `danger`, `water_edge`, `medical`), capacities, and metric areas. Register, monitor, and remove cameras (`POST /api/v1/cameras`, `POST /api/v1/cameras/{camera_id}/reconnect`).
- **Homography Calibration**: Open `CalibrationModal` in the Dashboard (or call `POST /api/v1/cameras/{camera_id}/calibrate`) to supply `>= 4` non-collinear image-to-ground point pairs so calibrated density (`p/m²`) is enabled.
- **User & Responder Profiles**: Provision responder profiles (`POST /api/v1/responders`) and review append-only audit logs (`audit_logs`) and security controls.
- **Exclusive Privilege**: Only `admin` can access admin-only endpoints (e.g., admin ping) and receives `control_room` escalations at `>= 300s` unacknowledged.

### 1.2 Supervisor (`supervisor`)
**Primary Surface**: Operator Dashboard (`VenueMap`, `KpiStrip`, `IncidentPanel`, `AnalyticsPanel`, `CameraWall`)
- **Live VenueMap Monitoring**: Monitor Leaflet zone polygons, Fruin LoS color states, camera markers, incident pins, and consenting responder locations in real time over `/ws/dashboard`.
- **Incident Escalation Oversight**: Receive automatic escalations when a `Notified` incident remains unacknowledged for `>= 180s` (`EscalationEngine`).
- **Responder Assignment & Dispatch**: Request congestion-aware responder rankings (`POST /api/v1/dispatch/candidates`) and assign responders to `Acknowledged` incidents (`POST /api/v1/incidents/{incident_id}/assign`).
- **Zone/Camera Operations**: Shares `admin` permissions for creating zones, registering cameras, calibrating homography, and updating any responder's availability/location when needed.

### 1.3 Security Personnel (`security`)
**Primary Surface**: Operator Dashboard (`CameraWall`, `IncidentPanel`, `VenueMap`) & Responder PWA
- **Danger-Zone & Congestion Monitoring**: Watch for `DangerZoneAlert` (`restricted`, `danger`, `water_edge` foot-point intrusions or `water_edge_density` breaches) and `CongestionEarlyWarning` alerts.
- **Camera Health & Reconnect**: Monitor `CameraWall` health badges (`healthy`, `degraded`, `offline`) and trigger manual reconnect (`POST /api/v1/cameras/{camera_id}/reconnect`) for degraded/offline cameras.
- **Incident Response**: Create incidents (`POST /api/v1/incidents`), acknowledge incoming security alerts, and coordinate crowd-flow redirection at bottlenecks.

### 1.4 Medical Personnel (`medical`)
**Primary Surface**: Responder PWA (`http://localhost:5174`) & Operator Dashboard
- **Medical Incident Dispatch**: Prioritized by `CongestionAwareDispatcher` skill matching when an incident is medical-related.
- **Responder PWA Workflow**: Log in to the Responder PWA, opt in to GPS sharing during active shifts, acknowledge assigned medical incidents, and mark them `Resolved` upon completion.
- **Offline Resilience**: If connectivity drops in dense crowds, acknowledge/resolve actions are queued in the PWA offline queue and flushed automatically on reconnect *(browser offline E2E is `NOT VERIFIED`)*.

### 1.5 Volunteer Responder (`volunteer`)
**Primary Surface**: Responder PWA (`http://localhost:5174`)
- **Shift Availability & GPS Opt-In**: Toggle availability (`PATCH /api/v1/responders/{responder_id}/availability`) and explicitly opt in/out of GPS sharing (`POST /api/v1/responders/{responder_id}/location`). Withdrawing consent immediately clears `lat`/`lon` to `null`.
- **Field Incident Execution**: View assigned incidents, navigate to the target zone, acknowledge receipt, and transition incidents to `Resolved` once crowd flow stabilizes or support arrives.
- **IDOR Guard**: Volunteers (and `security`/`medical` responders) can only update their **own** availability and GPS location (`current_user.sub == responder_id`); cross-responder updates return `HTTP 403 Forbidden`.

---

## 2. Incident Lifecycle (5-State FSM)

Incident states are defined by `IncidentStatus` in [`backend/contracts.py`](./backend/contracts.py) and enforced by `VALID_INCIDENT_TRANSITIONS` in [`backend/database.py`](./backend/database.py):

```text
Created ──▶ Notified ──▶ Acknowledged ──▶ Assigned ──▶ Resolved
   │                          ▲               ▲
   └──────────────────────────┘               │
                              └───────────────┘ (Acknowledged -> Resolved also permitted)
```

1. **`Created`**: Incident is logged via `POST /api/v1/incidents` or edge alert ingestion. `IncidentDeduplicator` merges duplicate alerts within **50 m** Haversine distance and **300 s** window (matching `zone_id` or normalized `title`).
2. **`Notified`**: Responders are alerted via WebSocket (`/ws/dashboard`) and configured notification channels (`pywebpush` / Telegram — both `NOT VERIFIED` live). `EscalationEngine` tracks unacknowledged time:
   - `>= 60 s`: escalates to `next_candidate`
   - `>= 180 s`: escalates to `supervisor`
   - `>= 300 s`: escalates to `control_room` (`admin`)
3. **`Acknowledged`**: A responder or operator confirms receipt (`POST /api/v1/incidents/{incident_id}/acknowledge`), halting further escalation.
4. **`Assigned`**: A specific responder is dispatched (`POST /api/v1/incidents/{incident_id}/assign`) using `CongestionAwareDispatcher` scoring.
5. **`Resolved`**: Incident is closed (`POST /api/v1/incidents/{incident_id}/resolve`) and recorded in the append-only `audit_logs`.

---

## 3. Responder PWA Workflow

1. **Authenticate**: Open `http://localhost:5174` and sign in via `POST /api/v1/auth/login` (note open finding `SEC-007`: JWT is currently stored in `localStorage`).
2. **GPS Consent**: Enable the explicit GPS consent toggle to share coordinates (`POST /api/v1/responders/{responder_id}/location`). Coordinates older than `AEGIS_GPS_STALE_THRESHOLD_SECONDS` (default `120 s`) are flagged `is_stale=true`.
3. **Receive & Act on Incidents**: View assigned incidents, tap **Acknowledge**, and tap **Resolve** when complete.
4. **Offline Queue**: Actions taken while offline are stored locally in `responder-pwa/src/offline/` and replayed when network connectivity returns.
