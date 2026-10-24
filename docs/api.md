# API overview

The application serves the UI and JSON API from the same origin. Mutations require an authenticated session cookie and an `X-Aegis-CSRF` header matching the `aegis_csrf` cookie. `POST /api/login` starts an eight-hour session; `POST /api/logout` clears it. The service is a development prototype with a single administrator account, not the requested multi-role production authorization system.

## Read routes

| Method and path | Purpose |
| --- | --- |
| `GET /healthz` | Unauthenticated liveness check for the container. |
| `GET /api/session` | Current session state and CSRF token. |
| `GET /api/health` | Authenticated service, database, and optional vision-adapter status. |
| `GET /api/overview` | Aggregated measurements, zone risk explanations, camera health, and active incidents. |
| `GET /api/events` | Server-sent overview updates every five seconds. |
| `GET /api/cameras` | Camera registry with redacted source URI and credentials. |
| `GET /api/cameras/{id}/stream` | Authenticated multipart MJPEG for a connected webcam, phone, or RTSP camera. |
| `GET /api/zones` | Venue-zone geometry, capacities, and configurable thresholds. |
| `GET /api/incidents?status=&severity=` | Incident records with optional status and severity filters. |
| `GET /api/analytics` | Aggregated occupancy snapshots and incident totals. |
| `GET /api/reports/incidents.csv` | Download a CSV incident report. |
| `GET /api/audit` | Recent camera, zone, and incident operator actions. |

## Mutations

| Method and path | Purpose |
| --- | --- |
| `POST /api/cameras` | Register a host webcam or RTSP/RTSPS camera. Credential-bearing URLs are parsed, sanitized, and credentials encrypted; query strings are rejected. |
| `POST /api/cameras/{id}/test` | Test the configured video/model adapter and start its independent workers. |
| `POST /api/mobile/pair` | Authenticated operator route that returns a five-minute, one-use phone pairing URL and QR image. |
| `POST /api/mobile/connect` | Phone route authenticated by the one-use `Authorization: Pair …` token; creates or reconnects a camera-local mobile source. |
| `POST /api/mobile/{id}/frame` | Phone ingest route authenticated by a temporary `Authorization: Bearer …` token; accepts bounded `image/jpeg` frames and optional camera GPS headers. |
| `POST /api/mobile/{id}/disconnect` | Stops a paired phone worker and invalidates its temporary ingest token. |
| `POST /api/incidents` | Create an operator-entered incident. |
| `POST /api/incidents/{id}/ack` | Acknowledge and assign an open incident to the signed-in operator. |
| `POST /api/incidents/{id}/resolve` | Resolve an acknowledged incident with an optional note. |
| `POST /api/zones` | Create a venue polygon with capacity and per-zone thresholds. Coordinates are normalized venue-map coordinates, not camera calibration. |
| `PATCH /api/zones/{id}` | Update capacity, safety rule, and density thresholds. |

Errors use JSON `{ "error": "..." }` responses with standard HTTP status codes. IDs are opaque strings. All stored timestamps are UTC ISO-8601; the interface renders local time in Asia/Kolkata.

## Data-source semantics

- The `demo` mode labels every built-in sample as simulation. It synthesizes counts, density, flow, risk indicators, camera scenes, and training incidents.
- The `live` camera adapter reports detector tracks per camera. Those are not de-duplicated venue occupancy. Density is shown only for a configured single-camera zone with an image boundary; validate calibration and surveyed area before relying on it.
- The mobile `/frame` endpoint stores no image files; it decodes each JPEG into an in-memory latest-frame slot for camera display and inference. The phone sends up to two frames per second. Mobile session tokens are held in process memory and expire after twelve hours or at Stop.
- A coarse persistent wide/low person-track cue may create a `fall` incident. It is explicitly unverified and is not a medical or validated fall diagnosis.
- RTSP URLs and credentials are not returned to browsers. Credentials require a configured Fernet key and the optional `cryptography` dependency.
- No endpoint dispatches an emergency response, broadcasts public-address content, or issues evacuation instructions.
