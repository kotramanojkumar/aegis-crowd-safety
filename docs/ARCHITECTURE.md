# Aegis Crowd Safety — System Architecture

> B.Tech final-year capstone project: privacy-preserving, real-time crowd density estimation, bottleneck detection, and pedestrian responder dispatch for Indian bathing ghats and large public venues.

---

## Table of Contents

- [1. Project Overview and Problem Statement](#1-project-overview-and-problem-statement)
- [2. System Objectives and Scope](#2-system-objectives-and-scope)
- [3. High-Level System Architecture](#3-high-level-system-architecture)
- [4. Component Responsibilities](#4-component-responsibilities)
- [5. Data Flow Diagram](#5-data-flow-diagram)
- [6. Camera Integration Architecture](#6-camera-integration-architecture)
- [7. YOLOX-Nano ONNX Detection Architecture](#7-yolox-nano-onnx-detection-architecture)
- [8. ByteTrack Tracking and Tripwire Counting](#8-bytetrack-tracking-and-tripwire-counting)
- [9. Hybrid Occupancy Estimation](#9-hybrid-occupancy-estimation)
- [10. Homography Calibration and Density Estimation](#10-homography-calibration-and-density-estimation)
- [11. Danger-Zone Detection and Congestion Indicators](#11-danger-zone-detection-and-congestion-indicators)
- [12. Incident State Machine and Emergency Dispatch](#12-incident-state-machine-and-emergency-dispatch)
- [13. Backend, Database, WebSocket, Dashboard, and Responder PWA](#13-backend-database-websocket-dashboard-and-responder-pwa)
- [14. Security Boundaries and Privacy Architecture](#14-security-boundaries-and-privacy-architecture)
- [15. Technology Stack and Dependencies](#15-technology-stack-and-dependencies)
- [16. Architecture Limitations and Future Improvements](#16-architecture-limitations-and-future-improvements)

---

## 1. Project Overview and Problem Statement

**Aegis Crowd Safety** is a privacy-preserving, real-time crowd density estimation, bottleneck detection, and pedestrian responder dispatch system. It is designed for Indian bathing ghats (Kumbh Mela, Makar Sankranti) and large public venues where crowd crushes pose lethal risks.

**Core privacy guarantees:**

- **Zero face recognition** — the detection model (YOLOX-Nano) emits bounding boxes only; no face embeddings, no re-identification features.
- **Zero biometrics** — track IDs are ephemeral integers with no biometric or cross-camera re-identification.
- **0-second raw frame persistence** — all video frames exist only in RAM (`bytes | bytearray`); no frame is ever written to disk at any layer.

This is a **B.Tech final-year capstone project** demonstrating a complete edge-to-dashboard crowd safety pipeline.

---

## 2. System Objectives and Scope

| Objective | Implementation |
| :--- | :--- |
| Real-time crowd counting across sparse-to-dense regimes | YOLOX-Nano (sparse/medium) + DM-Count (dense) with `RegimeAdaptiveController` hysteresis switching |
| Signed entry/exit flow counting via virtual tripwires | `TripwireCounter` using 2D cross-product signed direction with per-track deduplication |
| Hybrid Kalman occupancy fusion with uncertainty intervals | `HybridOccupancyEstimator` — 1D Kalman filter fusing tripwire flow deltas and density snapshots with 95% CI (±1.96σ) |
| Danger-zone intrusion and water-edge density monitoring | `DangerZoneMonitor` — foot-point polygon test on calibrated ground plane with dwell-time debounce and per-zone cooldown |
| Incident lifecycle management and congestion-aware dispatch | 5-state FSM (Created → Notified → Acknowledged → Assigned → Resolved), `IncidentDeduplicator`, `EscalationEngine`, OSRM pedestrian routing with Haversine fallback |
| Privacy-by-design with Indian DPDP Act 2023 alignment | 0s frame persistence, consent-gated GPS, no face/biometric processing, append-only audit logs |

---

## 3. High-Level System Architecture

The system is organized into three tiers:

```mermaid
flowchart TD
    subgraph EdgeTier["Edge Tier (Native Windows)"]
        CAM["USB / RTSP / Phone / Simulated Cameras"]
        DET["YOLOX-Nano ONNX Detector"]
        TRK["ByteTracker"]
        TW["TripwireCounter"]
        REG["RegimeAdaptiveController"]
        DM["DM-Count ONNX (Dense Regime)"]
        HYB["HybridOccupancyEstimator"]
        HOM["HomographyCalibrator"]
        DZ["DangerZoneMonitor"]
        PHY["PhysicsCongestionDetector"]
        PIPE["EdgeVisionPipeline"]

        CAM -->|"FramePacket (RAM only)"| DET
        DET -->|"DetectionBatch"| TRK
        TRK -->|"TrackingBatch"| TW
        TW -->|"in/out deltas"| HYB
        REG -->|"regime switch"| DM
        DM -->|"density snapshot"| HYB
        HOM -->|"pixel-to-metric"| DZ
        TRK -->|"tracks + velocity"| PHY
        HYB -->|"fused occupancy"| PIPE
        DZ -->|"zone alerts"| PIPE
        PHY -->|"congestion warnings"| PIPE
    end

    subgraph BackendTier["Backend Tier (FastAPI + Docker Infra)"]
        API["FastAPI v0.3.0"]
        AUTH["PBKDF2 + HS256 JWT + RBAC"]
        WS["WebSocket Hub"]
        INC["IncidentDeduplicator + EscalationEngine"]
        DISP["OSRM Router + Haversine Fallback"]
        NOTIF["Web Push + Telegram Dispatcher"]
        DB["PostgreSQL 16 + PostGIS 3.4"]
        VK["Valkey 8"]
        OSRM["OSRM (foot.lua)"]

        API --- AUTH
        API --- WS
        API --- INC
        API --- DISP
        API --- NOTIF
        API --- DB
        API --- VK
        DISP --- OSRM
    end

    subgraph FrontendTier["Frontend Tier"]
        DASH["Dashboard (React + Vite, localhost:5173)"]
        PWA["Responder PWA (React + Vite, localhost:5174)"]
    end

    PIPE -->|"TelemetryEvent via HTTP"| API
    WS -->|"real-time events"| DASH
    WS -->|"real-time events"| PWA
    DASH -->|"REST API"| API
    PWA -->|"REST API"| API
```

---

## 4. Component Responsibilities

### Edge Tier

| Module | File Path | Responsibility |
| :--- | :--- | :--- |
| `CameraAdapter` protocol | [`edge/camera_adapters/base.py`](file:///E:/One%20Man/edge/camera_adapters/base.py) | Defines `FramePacket` (RAM-only `bytes`), `AdapterHealth`, `CameraAdapter` protocol, `PhoneTransportSpec` (640px @ 2 Hz, HTTPS LAN) |
| `USBCameraAdapter` | [`edge/camera_adapters/usb.py`](file:///E:/One%20Man/edge/camera_adapters/usb.py) | OpenCV `cv2.CAP_DSHOW` capture with exponential backoff reconnect (0.5–8s) |
| `RTSPCameraAdapter` | [`edge/camera_adapters/rtsp.py`](file:///E:/One%20Man/edge/camera_adapters/rtsp.py) | RTSP stream via MediaMTX (`record: no`), OpenCV `VideoCapture` |
| `PhoneCameraAdapter` | [`edge/camera_adapters/phone.py`](file:///E:/One%20Man/edge/camera_adapters/phone.py) | LAN HTTPS JPEG push (via `mkcert`), QR pairing, 640px @ 2 Hz |
| `SimulatedCameraAdapter` | [`edge/camera_adapters/simulated.py`](file:///E:/One%20Man/edge/camera_adapters/simulated.py) | Deterministic synthetic frames for testing |
| `CameraStreamMonitor` | [`edge/camera_adapters/manager.py`](file:///E:/One%20Man/edge/camera_adapters/manager.py) | Thread-safe multi-camera manager with `BoundedFrameQueue`, background polling, and auto-reconnect |
| `YOLOXNanoDetector` | [`edge/detection/yolox_onnx.py`](file:///E:/One%20Man/edge/detection/yolox_onnx.py) | ONNX Runtime CPU inference: 416×416 letterbox, NCHW float32, grid/stride decode (8/16/32), person class 0 filter, greedy IoU NMS (0.45) |
| `ByteTracker` | [`edge/tracking/bytetrack.py`](file:///E:/One%20Man/edge/tracking/bytetrack.py) | Two-stage IoU matching (high ≥ 0.5, low ≥ 0.1), constant-velocity smoothing (α = 0.65), exponential velocity decay (0.9) |
| `TripwireCounter` | [`edge/tracking/bytetrack.py`](file:///E:/One%20Man/edge/tracking/bytetrack.py) | Signed 2D cross-product direction, per-track duplicate prevention, segment intersection test |
| `HybridOccupancyEstimator` | [`edge/fusion/hybrid_estimator.py`](file:///E:/One%20Man/edge/fusion/hybrid_estimator.py) | 1D Kalman filter: flow prediction (Q) + density snapshot correction (R), 95% CI (±1.96σ), zero-clamped |
| `HomographyCalibrator` | [`edge/fusion/homography.py`](file:///E:/One%20Man/edge/fusion/homography.py) | 4-point ground-plane homography (`cv2.findHomography`), pixel→metric projection, shoelace polygon area, Fruin Level of Service (A–F) |
| `DMCountONNXEstimator` | [`edge/density/dm_count_onnx.py`](file:///E:/One%20Man/edge/density/dm_count_onnx.py) | DM-Count ONNX wrapper: ImageNet normalization, density map integration with optional ROI polygon mask. **Live checkpoint NOT VERIFIED.** |
| `DangerZoneMonitor` | [`edge/fusion/danger_zones.py`](file:///E:/One%20Man/edge/fusion/danger_zones.py) | Foot-point polygon intrusion test on calibrated ground plane, dwell-time debounce (default 2s), per-zone cooldown (default 30s), water-edge density fallback |
| `PhysicsCongestionDetector` | [`edge/fusion/danger_zones.py`](file:///E:/One%20Man/edge/fusion/danger_zones.py) | `crowd_pressure = ρ × speed_variance`, `flow_conflict_ratio` (opposing velocity pairs), `density_trend` (Δρ/Δt). Zero learned anomaly detection. |
| `RegimeAdaptiveController` | [`edge/fusion/regime_switcher.py`](file:///E:/One%20Man/edge/fusion/regime_switcher.py) | Hysteresis switching: SPARSE→DENSE at θ_high = 0.72 p/m² (window 3), DENSE→SPARSE at θ_low = 0.43 p/m² (window 5), frame budget override |
| `EdgeVisionPipeline` | [`edge/telemetry/pipeline.py`](file:///E:/One%20Man/edge/telemetry/pipeline.py) | Full camera→detection→tracking→tripwire→fusion→telemetry pipeline with `BoundedFrameQueue`, `CPUAwareScheduler` (psutil throttling) |

### Backend Tier

| Module | File Path | Responsibility |
| :--- | :--- | :--- |
| FastAPI app | [`backend/main.py`](file:///E:/One%20Man/backend/main.py) | FastAPI v0.3.0 entrypoint with CORS (localhost:5173, 5174), middleware stack, auth routes, 5-role dev seed users |
| Auth | [`backend/auth.py`](file:///E:/One%20Man/backend/auth.py) | PBKDF2-HMAC-SHA256 (200k iterations, 16-byte salt), HS256 JWT (stdlib `hmac`/`json`/`base64`), `get_current_user` / `require_roles` FastAPI dependencies |
| Contracts | [`backend/contracts.py`](file:///E:/One%20Man/backend/contracts.py) | Pydantic v2 domain models: `TelemetryCountEvent`, `ResponderLocationUpdate` (consent-gated GPS), `Role` enum (admin/supervisor/security/medical/volunteer), `IncidentStatus` FSM, `LoginRequest`/`TokenResponse`/`UserClaims` |
| Database | [`backend/database.py`](file:///E:/One%20Man/backend/database.py) | `InMemoryAegisRepository` (thread-safe, process-wide) with `ZoneRecord`, `CameraRecord`, `IncidentRecord`, `ResponderRecord`, `AuditLogRecord`, capacity alert hysteresis. `PostgresPostGISRepository` adapter exists but **runtime NOT VERIFIED**. |
| Middleware | [`backend/middleware.py`](file:///E:/One%20Man/backend/middleware.py) | `SecurityHeadersMiddleware` (X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Cache-Control) and `SlidingWindowRateLimiter` (20 req/60s on login) |
| WebSocket Hub | [`backend/ws.py`](file:///E:/One%20Man/backend/ws.py) | `DashboardWebSocketManager`: JWT-authenticated `/ws/dashboard` endpoint, thread-safe broadcast, 5 event types (zone.count_updated, capacity.alert, incident.state_changed, camera.health_changed, responder.location_updated) |
| API Routes | [`backend/routes/`](file:///E:/One%20Man/backend/routes/) | zones, cameras, calibration, incidents, dispatch, responders, analytics |
| Incidents | [`backend/incidents/dedup_and_escalation.py`](file:///E:/One%20Man/backend/incidents/dedup_and_escalation.py) | `IncidentDeduplicator` (50m radius, 300s window, Haversine distance, zone/title matching, audit trail). `EscalationEngine` (next_candidate 60s → supervisor 180s → control_room 300s). |
| Dispatch | [`backend/dispatch/osrm_router.py`](file:///E:/One%20Man/backend/dispatch/osrm_router.py) | `OSRMClient` (OSRM `/table/v1/foot` with stdlib HTTP), `HaversineRouteEstimator` fallback (1.3 m/s walking), `CongestionAwareDispatcher` (multi-factor scoring: ETA, skill match, workload, staleness; density-adjusted ETA) |
| Notifications | [`backend/notifications/dispatcher.py`](file:///E:/One%20Man/backend/notifications/dispatcher.py) | `NotificationDispatcher`: Web Push (`pywebpush`) + Telegram Bot API, honest unconfigured/failed reporting |
| Pairing | [`backend/pairing.py`](file:///E:/One%20Man/backend/pairing.py) | QR pairing flow: 256-bit token (SHA-256 stored), one-use redemption, camera session bearer, RAM-only frame resize (640px cap), GPS consent enforcement |
| Telemetry Ingest | [`backend/telemetry_ingest.py`](file:///E:/One%20Man/backend/telemetry_ingest.py) | Telemetry ingestion API router for edge pipeline events |
| Config | [`backend/config.py`](file:///E:/One%20Man/backend/config.py) | Centralized settings (JWT secret, expiry, GPS stale threshold, environment) |

### Frontend Tier

| Module | File Path | Responsibility |
| :--- | :--- | :--- |
| Dashboard | [`dashboard/`](file:///E:/One%20Man/dashboard/) | React + TypeScript + Vite (localhost:5173): `VenueMap` (Leaflet), `CameraWall`, `KpiStrip`, `IncidentPanel`, `AnalyticsPanel`, `CalibrationModal`. Real-time WebSocket updates, JWT auth (sessionStorage). |
| Responder PWA | [`responder-pwa/`](file:///E:/One%20Man/responder-pwa/) | React + Vite PWA (localhost:5174): offline queue (`IndexedDB`-style flush), explicit GPS consent toggle, incident acknowledge/resolve workflow, stale location detection, Web Push notification permission, service worker (`sw.js`). |

---

## 5. Data Flow Diagram

```mermaid
sequenceDiagram
    participant Cam as Camera (RAM only)
    participant Det as YOLOX-Nano Detector
    participant Trk as ByteTracker
    participant TW as TripwireCounter
    participant Hyb as HybridOccupancyEstimator
    participant DZ as DangerZoneMonitor
    participant Pipe as EdgeVisionPipeline
    participant API as FastAPI Backend
    participant WS as WebSocket Hub
    participant Dash as Dashboard / PWA

    Cam->>Det: FramePacket (bytes, never persisted)
    Det->>Trk: DetectionBatch (person bboxes)
    Trk->>TW: TrackingBatch (ephemeral track IDs)
    TW->>Hyb: Signed flow deltas (in_delta, out_delta)
    Note over Hyb: Kalman predict (flow) + update (density snapshot)
    Hyb->>Pipe: HybridOccupancyResult (estimate ± 1.96σ)
    Trk->>DZ: Tracks (foot-points on calibrated ground plane)
    DZ->>Pipe: DangerZoneAlert / CongestionEarlyWarning
    Pipe->>API: TelemetryEvent (HTTP POST)
    API->>WS: Broadcast envelope {event, ts, data}
    WS->>Dash: Real-time zone counts, alerts, incidents
```

---

## 6. Camera Integration Architecture

| Source | Adapter | Transport | Key Details |
| :--- | :--- | :--- | :--- |
| **USB** | `USBCameraAdapter` | `cv2.CAP_DSHOW` (Windows) | Exponential backoff reconnect (0.5–8s), configurable JPEG encoding in RAM |
| **RTSP** | `RTSPCameraAdapter` | MediaMTX (`record: no`) | OpenCV `VideoCapture` with RTSP URL, reconnect on read failure |
| **Phone** | `PhoneCameraAdapter` | LAN HTTPS (`mkcert`) | QR pairing with 256-bit one-use token, 640px @ 2 Hz JPEG push, GPS consent enforcement |
| **Simulated** | `SimulatedCameraAdapter` | In-memory synthetic | Deterministic frames for testing; `is_simulated=True` enforced |

All adapters implement the `CameraAdapter` protocol defined in [`edge/camera_adapters/base.py`](file:///E:/One%20Man/edge/camera_adapters/base.py). The `CameraStreamMonitor` in [`edge/camera_adapters/manager.py`](file:///E:/One%20Man/edge/camera_adapters/manager.py) manages multi-camera lifecycle with per-camera `BoundedFrameQueue` (default max 4 frames, oldest dropped on overflow) and a background polling thread with auto-reconnect.

---

## 7. YOLOX-Nano ONNX Detection Architecture

**Model:** [`models/yolox_nano.onnx`](file:///E:/One%20Man/models/yolox_nano.onnx) — Apache-2.0 license, 3.66 MB (3,659,407 bytes)

**Preprocessing:**
1. Decode `FramePacket.frame_data` (bytes) to BGR ndarray in RAM
2. Letterbox resize to 416 × 416, pad value 114
3. Transpose to NCHW float32

**Inference:**
- ONNX Runtime `InferenceSession` with `CPUExecutionProvider` default
- Grid/stride decode: strides 8, 16, 32 → anchor grid per feature level
- Person class filter: `class_id == 0`
- Confidence threshold: 0.25 (objectness × class score)

**Postprocessing:**
- Greedy IoU Non-Maximum Suppression with IoU threshold 0.45
- Output: `DetectionBatch` of `Detection(x1, y1, x2, y2, confidence, label="person")`

**Measured performance (CPU):** p50 = 11.61 ms, p95 = 14.86 ms

> Source: [`edge/detection/yolox_onnx.py`](file:///E:/One%20Man/edge/detection/yolox_onnx.py)

---

## 8. ByteTrack Tracking and Tripwire Counting

### ByteTracker

**Two-stage IoU matching** (implemented via `scipy.optimize.linear_sum_assignment`):
1. **Stage 1:** Match all existing tracks against high-confidence detections (≥ 0.5) using IoU cost matrix
2. **Stage 2:** Match remaining unmatched tracks against low-confidence detections (≥ 0.1) with lower IoU threshold

**Constant-velocity smoothing:**
- Internal state: `(cx, cy, w, h, vx, vy)` per track
- Update: exponential moving average with α = 0.65 for position/size, velocity smoothed as `vx = α·dx + (1−α)·vx`
- Prediction: constant-velocity extrapolation with exponential velocity decay (factor 0.9)
- Track pruning: `max_time_lost` (default 30 frames)

### TripwireCounter

- **Foot-point extraction:** bottom-center of bounding box `((x1+x2)/2, y2)`
- **Signed direction:** 2D cross-product `(a−origin) × (b−origin)` determines crossing direction relative to the tripwire line segment
- **Segment intersection test:** closed 2D segments with bounding-box fast rejection
- **Per-track deduplication:** each `track_id` can cross the tripwire at most once (stored in `_counted_track_ids` set)

> Source: [`edge/tracking/bytetrack.py`](file:///E:/One%20Man/edge/tracking/bytetrack.py)

---

## 9. Hybrid Occupancy Estimation

The `HybridOccupancyEstimator` implements a **1D Kalman filter** that fuses two information sources:

```mermaid
flowchart LR
    TW["TripwireCounter\n(in_delta, out_delta)"] -->|"predict_flow"| KF["Kalman Filter\nState: x̂ (occupancy)"]
    DM["DM-Count\n(density snapshot)"] -->|"update_density"| KF
    KF -->|"HybridOccupancyResult"| OUT["estimate ± 1.96σ"]
```

| Step | Operation | Equation |
| :--- | :--- | :--- |
| **Prediction** | Signed flow delta | x̂ = max(0, x̂ + (in − out)), P = P + Q |
| **Measurement update** | Density snapshot correction | K = P / (P + R), x̂ = max(0, x̂ + K·(z − x̂)), P = (1 − K)·P |
| **Confidence interval** | 95% CI | [max(0, x̂ − 1.96√P), x̂ + 1.96√P] |

- Default process noise Q = 0.5, measurement noise R = 4.0
- Estimate is zero-clamped (non-negative occupancy)
- `correction_source` tracks whether the last update was `"tripwire_flow"` or `"density_snapshot"`

> Source: [`edge/fusion/hybrid_estimator.py`](file:///E:/One%20Man/edge/fusion/hybrid_estimator.py)

---

## 10. Homography Calibration and Density Estimation

**Calibration:**
- ≥ 4 non-collinear image↔ground correspondence points
- `cv2.findHomography` → 3×3 homography matrix H
- Collinearity and singularity validation

**Projection:**
- Image foot-point (u, v) → ground-plane coordinates (x_m, y_m) via `H · [u, v, 1]ᵀ`
- Projective division by w component (with infinity guard)

**Density estimation:**
- Ground-plane polygon area via shoelace formula
- Physical crowd density = count / area_m2 (persons/m²)
- **Uncalibrated cameras cannot report calibrated density** — `is_calibrated` guard enforced

**Fruin Level of Service classification:**

| LOS | Density (p/m²) |
| :--- | :--- |
| A | < 0.31 |
| B | 0.31–0.43 |
| C | 0.43–0.72 |
| D | 0.72–1.08 |
| E | 1.08–2.17 |
| F | ≥ 2.17 |

> Source: [`edge/fusion/homography.py`](file:///E:/One%20Man/edge/fusion/homography.py)

---

## 11. Danger-Zone Detection and Congestion Indicators

### DangerZoneMonitor

- Operates on **calibrated ground-plane metric coordinates** (never raw camera GPS)
- **Foot-point polygon intrusion test** (`point_in_polygon` with ray-casting and on-segment detection)
- Zone types: `restricted`, `danger`, `water_edge`
- **Dwell-time debounce:** track must remain in zone for configurable duration (default 2s) before alert fires
- **Per-zone cooldown:** minimum interval between consecutive alerts for the same zone (default 30s)
- **Water-edge density fallback:** triggers `water_edge_density` alerts when calibrated density in a water-edge zone exceeds threshold (default 0.72 p/m²)

### PhysicsCongestionDetector

All indicators are **deterministic physics-based** — zero learned anomaly detection:

| Indicator | Formula | Default Threshold |
| :--- | :--- | :--- |
| `crowd_pressure` | ρ × speed_variance | ≥ 0.5 |
| `flow_conflict_ratio` | opposing velocity pairs / total pairs | ≥ 0.25 |
| `density_trend` | Δρ / Δt (persons/m²/s) | ≥ 0.2 |

- Severity: `warning` if 1 indicator breached, `critical` if ≥ 2 or pressure ≥ 2× threshold
- Emits `CongestionEarlyWarning` with all measured indicators and triggered reasons

> Source: [`edge/fusion/danger_zones.py`](file:///E:/One%20Man/edge/fusion/danger_zones.py)

---

## 12. Incident State Machine and Emergency Dispatch

### Incident FSM

```mermaid
stateDiagram-v2
    [*] --> Created
    Created --> Notified
    Created --> Acknowledged
    Notified --> Acknowledged
    Acknowledged --> Assigned
    Acknowledged --> Resolved
    Assigned --> Resolved
    Resolved --> [*]
```

Transition rules are enforced in [`backend/database.py`](file:///E:/One%20Man/backend/database.py) via `VALID_INCIDENT_TRANSITIONS` with `InvalidStateTransitionError`.

### IncidentDeduplicator

- **Spatial criterion:** Haversine distance ≤ 50 m
- **Temporal criterion:** created_at within 300s window
- **Matching:** same `zone_id` or same normalized `title`
- **Merge history:** preserved as audit trail with distance, time delta, and timestamp

### EscalationEngine

| Elapsed Time (Notified, unacknowledged) | Escalation Level | Target Role |
| :--- | :--- | :--- |
| ≥ 60s | `next_candidate` | responder |
| ≥ 180s | `supervisor` | supervisor |
| ≥ 300s | `control_room` | admin |

Each escalation level fires at most once per incident (tracked in `_emitted_levels`).

### Congestion-Aware Dispatch

The `CongestionAwareDispatcher` in [`backend/dispatch/osrm_router.py`](file:///E:/One%20Man/backend/dispatch/osrm_router.py) scores eligible responders using:

- **ETA** from OSRM pedestrian routing (`/table/v1/foot`) or Haversine fallback (1.3 m/s walking speed)
- **Density-adjusted ETA:** `eta_adjusted = eta_base × (1 + density_factor × density_p_m2)` (default factor 0.3)
- **Multi-factor scoring:** weighted sum of `eta_norm` (0.5), `skill_mismatch` (0.2), `workload_norm` (0.2), `staleness_norm` (0.1)
- **Skill matching:** role-based affinity (medical incidents prefer medical responders)
- **Strategies:** `congestion_aware` (default) or `nearest_by_distance`

> Sources: [`backend/incidents/dedup_and_escalation.py`](file:///E:/One%20Man/backend/incidents/dedup_and_escalation.py), [`backend/dispatch/osrm_router.py`](file:///E:/One%20Man/backend/dispatch/osrm_router.py)

---

## 13. Backend, Database, WebSocket, Dashboard, and Responder PWA

### Backend

- **FastAPI 0.3.0** with Pydantic v2 strict contracts (`extra="forbid"`)
- CORS allows `localhost:5173` (dashboard) and `localhost:5174` (responder PWA)
- Middleware stack: `SlidingWindowRateLimiter` → `SecurityHeadersMiddleware` → `CORSMiddleware`
- Dev seed users for all 5 roles (admin, supervisor, security, medical, volunteer) — skipped in production

### Database

- **PostgreSQL 16 + PostGIS 3.4** (Docker via `postgis/postgis:16-3.4`) — schema in [`backend/migrations/001_initial_schema.sql`](file:///E:/One%20Man/backend/migrations/001_initial_schema.sql)
- 9 tables: `zones` (GIST spatial index), `cameras`, `camera_sources`, `counts`, `incidents`, `responders` (GPS consent constraint), `responder_availability`, `notification_state`, `audit_logs` (append-only trigger)
- **Runtime: `InMemoryAegisRepository`** is the active process-wide repository. `PostgresPostGISRepository` adapter exists but **runtime NOT VERIFIED**.

### Infrastructure (Docker Compose)

Defined in [`infra/docker-compose.yml`](file:///E:/One%20Man/infra/docker-compose.yml):

| Service | Image | Port | License |
| :--- | :--- | :--- | :--- |
| PostgreSQL + PostGIS | `postgis/postgis:16-3.4` | 5432 | PostgreSQL License |
| Valkey 8 | `valkey/valkey:8-alpine` | 6379 | BSD-3-Clause |
| OSRM | `osrm/osrm-backend:latest` | 5000 | BSD-2-Clause |

> [!NOTE]
> The edge tier (Python USB/phone/RTSP camera ingest) and MediaMTX run **natively on Windows** because Docker Desktop (WSL2) does not expose USB UVC webcams without `usbipd-win`.

### WebSocket Hub

- Endpoint: `/ws/dashboard` with JWT authentication (query param `?token=` or `Authorization: Bearer`)
- 5 event types: `zone.count_updated`, `capacity.alert`, `incident.state_changed`, `camera.health_changed`, `responder.location_updated`
- Thread-safe `DashboardWebSocketManager` with stale connection cleanup

### Dashboard

[`dashboard/`](file:///E:/One%20Man/dashboard/) — React + TypeScript + Vite (localhost:5173):

| Component | File | Responsibility |
| :--- | :--- | :--- |
| `VenueMap` | [`dashboard/src/components/VenueMap.tsx`](file:///E:/One%20Man/dashboard/src/components/VenueMap.tsx) | Leaflet map with zone polygons, camera markers, responder positions, incident pins |
| `CameraWall` | [`dashboard/src/components/CameraWall.tsx`](file:///E:/One%20Man/dashboard/src/components/CameraWall.tsx) | Camera grid with health status, register/remove/reconnect actions |
| `KpiStrip` | [`dashboard/src/components/KpiStrip.tsx`](file:///E:/One%20Man/dashboard/src/components/KpiStrip.tsx) | Real-time KPI summary: total people, active cameras, open incidents, available responders |
| `IncidentPanel` | [`dashboard/src/components/IncidentPanel.tsx`](file:///E:/One%20Man/dashboard/src/components/IncidentPanel.tsx) | Incident list with acknowledge/assign/resolve actions |
| `AnalyticsPanel` | [`dashboard/src/components/AnalyticsPanel.tsx`](file:///E:/One%20Man/dashboard/src/components/AnalyticsPanel.tsx) | Analytics summary and zone-level metrics |
| `CalibrationModal` | [`dashboard/src/components/CalibrationModal.tsx`](file:///E:/One%20Man/dashboard/src/components/CalibrationModal.tsx) | Homography calibration point entry UI |

### Responder PWA

[`responder-pwa/`](file:///E:/One%20Man/responder-pwa/) — React + Vite PWA (localhost:5174):

- **Offline queue:** enqueues acknowledge/resolve actions when offline, flushes on reconnection
- **GPS consent:** explicit opt-in toggle; coordinates cleared when consent is false
- **Incident workflow:** view assigned incidents, acknowledge, resolve with status badges
- **Service worker:** [`responder-pwa/public/sw.js`](file:///E:/One%20Man/responder-pwa/public/sw.js) for offline caching
- **Web Push notification permission:** prompts for browser notification consent

---

## 14. Security Boundaries and Privacy Architecture

> See also: [`docs/privacy.md`](file:///E:/One%20Man/docs/privacy.md) and [`docs/SECURITY_AUDIT.md`](file:///E:/One%20Man/docs/SECURITY_AUDIT.md)

### Privacy-by-Design

| Guarantee | Enforcement Point |
| :--- | :--- |
| Zero face recognition | YOLOX-Nano emits bounding boxes only; no face embeddings or re-ID features |
| Zero biometrics | Track IDs are ephemeral integers; `_counted_track_ids` cleared per tripwire lifecycle |
| 0s frame persistence | `FramePacket.frame_data` is `bytes | bytearray` (RAM-only); `TypeError` raised for non-bytes; no disk path abstractions at the adapter layer |
| Consent-gated GPS | `ResponderLocationUpdate` clears lat/lon when `gps_consent=False`; `PhoneFrameResponse` enforces `GPS_SCOPE_NOTE` |
| Append-only audit logs | `audit_logs` table has `BEFORE UPDATE OR DELETE` trigger raising exception; `InMemoryAegisRepository` mirrors this as append-only list |

### Authentication and Authorization

| Layer | Mechanism |
| :--- | :--- |
| Password hashing | PBKDF2-HMAC-SHA256, 200k iterations, 16-byte random salt |
| JWT signing | HS256 via Python stdlib `hmac` (no external JWT library) |
| RBAC | 5 roles: admin, supervisor, security, medical, volunteer. `require_roles()` FastAPI dependency. |
| WebSocket auth | JWT verified on connection; rejected with `WS_1008_POLICY_VIOLATION` |
| Rate limiting | Sliding-window per-IP on `/api/v1/auth/login` (20 req / 60s), env-configurable |

### Security Headers

Applied by `SecurityHeadersMiddleware`:
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: no-referrer`
- `Cache-Control: no-store` (on `/api/v1/*` responses)

### Open Findings

Three **Medium** findings from [`docs/SECURITY_AUDIT.md`](file:///E:/One%20Man/docs/SECURITY_AUDIT.md):
- **SEC-007**, **SEC-008**, **SEC-009** — refer to audit document for details

---

## 15. Technology Stack and Dependencies

> Full registry with SHA-256 checksums: [`eval/LICENSE_REGISTRY.md`](file:///E:/One%20Man/eval/LICENSE_REGISTRY.md)

| Component | Role | License |
| :--- | :--- | :--- |
| YOLOX-Nano | Sparse/medium person detection | Apache-2.0 |
| DM-Count | High-density crowd counting | MIT |
| ByteTrack | Multi-object tracking | MIT |
| ONNX Runtime | Cross-platform inference | MIT |
| OpenVINO | Intel CPU/iGPU acceleration (optional) | Apache-2.0 |
| FastAPI | Backend API framework | MIT |
| PostgreSQL 16 + PostGIS 3.4 | Spatial database | PostgreSQL License |
| Valkey 8 | Ephemeral state store | BSD-3-Clause |
| OSRM | Pedestrian routing (`foot.lua`) | BSD-2-Clause |
| MediaMTX | RTSP/WebRTC media router | MIT |
| mkcert | LAN HTTPS certificates | BSD-3-Clause |
| Tauri v2 | Desktop operator shell | MIT / Apache-2.0 |
| React + Vite | Dashboard and PWA frontend | MIT |
| pywebpush | Web Push notifications | MPL-2.0 |

---

## 16. Architecture Limitations and Future Improvements

> [!WARNING]
> The following components exist in source but have **NOT been verified** at runtime:

| Limitation | Detail |
| :--- | :--- |
| DM-Count checkpoint inference | `DMCountONNXEstimator` interface exists; no verified `.onnx` checkpoint is shipped in `models/` |
| PostgreSQL/PostGIS runtime | Schema and `PostgresPostGISRepository` adapter exist; runtime uses `InMemoryAegisRepository` |
| Live OSRM routing | `OSRMClient` falls back to `HaversineRouteEstimator` when OSRM is unreachable |
| RTSP via MediaMTX | `RTSPCameraAdapter` implemented; live MediaMTX stream **NOT VERIFIED** |
| Phone camera pairing | `PairingTokenStore` and frame ingest implemented; end-to-end LAN HTTPS flow **NOT VERIFIED** |

**Architectural constraints:**

| Constraint | Impact |
| :--- | :--- |
| Single-process in-memory state | Rate limiter, pairing store, and repository are process-local `dict`/`deque` objects; state lost on restart |
| No horizontal scaling | Valkey pub/sub for multi-process WebSocket broadcast is deferred |
| No GPU/NPU acceleration tested | ONNX Runtime runs on `CPUExecutionProvider`; OpenVINO integration is listed but not tested |
| No automated cross-camera calibration | Each camera requires manual 4-point homography calibration |
| Single-camera pipeline | `EdgeVisionPipeline` processes one camera; multi-camera orchestration uses `CameraStreamMonitor` polling |
