# CrowdSafety API Contract (v1)

All REST endpoints are prefixed with `/api/v1` except `/healthz` and `/ws/live`.
OpenAPI / Swagger UI is served at `/docs` and `/openapi.json`.
All timestamps are UTC ISO-8601. Errors return `{ "detail": "...", "code": "..." }`.

---

## 1. Liveness & System Health

### `GET /healthz`
Unauthenticated liveness check.
**Response `200 OK`:**
```json
{
  "status": "ok",
  "service": "crowdsafety-backend",
  "db": "up",
  "redis": "up"
}
```

### `GET /api/v1/health` (Auth required)
Detailed system, vision worker, and resource health.
**Response `200 OK`:**
```json
{
  "status": "ok",
  "uptime_seconds": 142.5,
  "cpu_percent": 18.4,
  "memory_percent": 41.2,
  "gpu_available": false,
  "cameras": { "total": 2, "online": 1, "degraded": 0, "offline": 1 },
  "workers": [
    { "worker_id": "vision-1", "fps": 12.1, "inference_ms": 42.0, "status": "ok" }
  ]
}
```

---

## 2. Single-Admin Authentication & First-Run Setup

### `GET /api/v1/auth/status`
**Response `200 OK`:**
```json
{
  "initialized": false,
  "totp_required": false
}
```

### `POST /api/v1/auth/setup`
Creates the single administrator account (only allowed when `initialized == false`).
**Request:**
```json
{
  "username": "operator",
  "password": "a-very-strong-password-123",
  "venue_name": "Central Station Concourse"
}
```
**Response `201 Created`:**
```json
{
  "username": "operator",
  "venue_name": "Central Station Concourse",
  "access_token": "<jwt>",
  "token_type": "bearer"
}
```

### `POST /api/v1/auth/login`
Rate-limited (e.g., 5 attempts / 60s per IP). Sets `HttpOnly` refresh cookie `cs_refresh`.
**Request:**
```json
{
  "username": "operator",
  "password": "a-very-strong-password-123",
  "totp_code": null
}
```
**Response `200 OK`:**
```json
{
  "access_token": "<jwt>",
  "token_type": "bearer",
  "expires_in": 900,
  "username": "operator"
}
```

### `POST /api/v1/auth/refresh`
Uses `cs_refresh` cookie to issue a new short-lived `access_token`.

### `POST /api/v1/auth/logout`
Revokes refresh cookie and logs audit event.

### `POST /api/v1/auth/totp/setup` & `POST /api/v1/auth/totp/verify`
Optional TOTP 2FA enrollment for the single administrator.

---

## 3. Cameras & Phone Pairing

### `GET /api/v1/cameras/devices`
Probes local USB video devices (indices `0–9`, `DSHOW -> MSMF -> default` on Windows) and returns ready devices with resolution and backend.

### `GET /api/v1/cameras`
Returns registered cameras (RTSP credentials redacted).

### `POST /api/v1/cameras`
**Request:**
```json
{
  "name": "Gate A Fixed",
  "source_type": "rtsp",
  "source_uri": "rtsp://user:pass@192.168.1.50:554/stream1",
  "mount_type": "fixed",
  "floor_label": "Ground Floor",
  "map_position": { "x": 0.42, "y": 0.65 }
}
```
`source_type` enum: `rtsp | onvif | webcam | file | mobile`.
`mount_type` enum: `fixed | situational_view`.

### `PATCH /api/v1/cameras/{id}` & `DELETE /api/v1/cameras/{id}`
Update metadata/placement or delete camera.

### `POST /api/v1/cameras/{id}/test`
Tests stream connectivity and returns latency + sample frame dimensions.

### `GET /api/v1/cameras/{id}/stream`
Authenticated MJPEG stream (`multipart/x-mixed-replace`) with optional query flags: `?boxes=1&zones=1&blur_faces=0`.

### `POST /api/v1/mobile/pair`
Creates a single-use 2-minute pairing token and QR data URI.
**Response `201 Created`:**
```json
{
  "pair_token": "pair_...",
  "connect_url": "https://10.76.65.214:8765/connect?token=pair_...",
  "qr_svg": "<svg>...</svg>",
  "expires_at": "2026-12-02T13:02:00Z"
}
```

### `POST /api/v1/mobile/connect`
Authenticated via `Authorization: Pair <pair_token>`. Single-use; marks token consumed and returns a scoped camera ingest JWT (`camera_id`, `ingest_token`).

### `POST /api/v1/mobile/{id}/telemetry`
Authenticated via `Authorization: Bearer <ingest_token>`. Updates GPS `(lat, lng)`, `battery_pct`, `facing_mode`.

### `POST /api/v1/mobile/{id}/frame` & `WS /ws/mobile/{id}/ingest?token=...`
Phone ingest routes authenticated by the temporary `ingest_token`; accepts binary JPEG frames over WebSocket (8–10 FPS, 640px) or `image/jpeg` POST fallback.

### `GET /api/v1/mobile/pair-status?token=...` & `POST /api/v1/mobile/{id}/diagnostics`
Updates pairing diagnostics (`phone_page_opened`, `permissions_granted`, `last_error`) surfaced on `GET /api/v1/debug/pipeline`.

### `POST /api/v1/mobile/{id}/disconnect` & `POST /api/v1/mobile/{id}/revoke`
Stops mobile camera and invalidates ingest token.

---

## 3A. Venues & Camera Groups (Floors / Buildings)
- `GET /api/v1/venue` & `PUT /api/v1/venue` — venue name, type, address.
- `GET /api/v1/venue/overview` — all groups with occupancy, effective capacity, utilization %, status (`Normal | Warning | Critical | Offline`), and unassigned cameras.
- `GET/POST /api/v1/groups`, `PATCH/DELETE /api/v1/groups/{id}`, `POST /api/v1/groups/reorder`
- `POST /api/v1/groups/{id}/cameras` — link/unlink cameras to a group (`{ "camera_ids": [...] }`).
- `POST /api/v1/groups/{id}/floor-plan` — upload PNG/JPG/WEBP floor plan image.
- `GET /api/v1/groups/{id}/dashboard` — group summary, cameras, alerts, incidents, trend, peak, average.

## 4. Zones, Tripwires & Alert Rules

### `GET /api/v1/zones` / `POST /api/v1/zones` / `PATCH /api/v1/zones/{id}` / `DELETE /api/v1/zones/{id}`
```json
{
  "camera_id": "uuid",
  "name": "Platform 1 Edge",
  "zone_type": "danger",
  "polygon_norm": [[0.1, 0.2], [0.8, 0.2], [0.8, 0.5], [0.1, 0.5]],
  "area_sqm": 24.0,
  "max_occupancy": 20,
  "density_limit": 2.5,
  "dwell_limit_sec": 30,
  "is_calibrated": true
}
```

### `GET /api/v1/tripwires` / `POST /api/v1/tripwires` / `PATCH /api/v1/tripwires/{id}` / `DELETE /api/v1/tripwires/{id}`
```json
{
  "camera_id": "uuid",
  "name": "Main Entry Gate",
  "line_norm": [[0.2, 0.7], [0.8, 0.7]],
  "direction_vec": [0.0, -1.0]
}
```

### `GET /api/v1/rules` / `POST /api/v1/rules` / `PATCH /api/v1/rules/{id}` / `DELETE /api/v1/rules/{id}`
Supports `rule_type` (`overcrowding | intrusion | dwell | counter_flow | abnormal_motion | fall | fight | abandoned_object | fire_smoke`), `severity` (`info | warning | critical`), `schedule_cron`, `cooldown_sec`, `escalate_after_sec`, `muted`.

---

## 5. Alerts & Incidents

### `GET /api/v1/alerts`
Filter by `status`, `severity`, `camera_id`, `zone_id`.
### `POST /api/v1/alerts/{id}/ack`
### `POST /api/v1/alerts/{id}/false-alarm`
### `POST /api/v1/alerts/{id}/convert-incident`

### `GET /api/v1/incidents` / `POST /api/v1/incidents` / `GET /api/v1/incidents/{id}`
### `POST /api/v1/incidents/{id}/transition`
Valid transitions:
- `created -> acknowledged | closed`
- `acknowledged -> assigned | in_progress | resolved`
- `assigned -> in_progress | resolved`
- `in_progress -> resolved`
- `resolved -> closed | in_progress`
### `POST /api/v1/incidents/{id}/notes`
### `GET /api/v1/incidents/{id}/report.pdf`

---

## 6. Responders & No-Login Response Page

### `GET /api/v1/responders` / `POST /api/v1/responders` / `PATCH /api/v1/responders/{id}` / `DELETE /api/v1/responders/{id}`
`team` enum: `security | medical | fire | police`.

### `POST /api/v1/incidents/{id}/dispatch`
Assigns a responder (or broadcasts to a team), creates one-time expiring token(s), and dispatches via configured adapters.

### `GET /api/v1/respond/{token}` (No login, token-gated)
Returns sanitized incident summary, zone/location, and current dispatch status.

### `POST /api/v1/respond/{token}` (No login, token-gated)
**Request:**
```json
{
  "action": "accept",
  "eta_minutes": 4,
  "note": "Heading to Gate A now",
  "lat": 28.6139,
  "lng": 77.2090
}
```
`action` enum: `accept | decline | reached | note`.

---

## 7. Analytics, Prediction, Evacuation & Settings

- `GET /api/v1/analytics/overview?window_hours=24`
- `GET /api/v1/analytics/heatmap?camera_id=...`
- `GET /api/v1/analytics/prediction?zone_id=...&horizon_min=20`
- `GET /api/v1/analytics/evacuation`
- `GET /api/v1/exports/{format}` (`csv | xlsx | pdf`)
- `GET /api/v1/audit?limit=100&offset=0`
- `GET /api/v1/settings` / `PUT /api/v1/settings`

---

## 8. WebSocket Channel (`/ws/live?token=<jwt>`)

Server emits JSON frames:
```json
{
  "type": "telemetry.update | alert.created | alert.escalated | incident.updated | responder.updated | camera.status",
  "timestamp": "2026-12-02T13:00:00Z",
  "payload": {}
}
```

---

## 9. Vision-to-Backend Redis Event Schemas

### `vision.telemetry`
```json
{
  "schema_version": "1.0",
  "camera_id": "uuid",
  "timestamp": "2026-12-02T13:00:00Z",
  "fps": 12.4,
  "inference_ms": 38.2,
  "tracks_count": 14,
  "zones": [
    { "zone_id": "uuid", "occupancy": 11, "density_sqm": 1.38, "avg_speed": 0.92, "max_dwell_sec": 45 }
  ],
  "tripwires": [
    { "tripwire_id": "uuid", "in_delta": 2, "out_delta": 1 }
  ]
}
```

### `vision.alert`
```json
{
  "schema_version": "1.0",
  "event_id": "uuid",
  "camera_id": "uuid",
  "zone_id": "uuid",
  "rule_id": "uuid",
  "alert_type": "overcrowding",
  "severity": "critical",
  "measured_value": 4.2,
  "threshold_value": 3.5,
  "explanation": "Zone 'Gate A' density 4.20 p/m2 exceeded limit 3.50 p/m2 for 6s",
  "snapshot_key": "snapshots/2026/12/02/evt_123.jpg",
  "clip_key": "clips/2026/12/02/evt_123.mp4",
  "timestamp": "2026-12-02T13:00:02Z"
}
```
