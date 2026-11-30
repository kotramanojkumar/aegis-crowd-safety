# Aegis Crowd Safety

**Aegis Crowd Safety** is a privacy-preserving, real-time crowd density estimation, bottleneck detection, and pedestrian responder dispatch **B.Tech final-year capstone prototype** designed for Indian bathing ghats (such as Kumbh Mela and Makar Sankranti gatherings) and large public venues.

> [!IMPORTANT]
> **Capstone Prototype Status**: This repository is an academic capstone prototype, **not** a production-ready deployment. Several external integrations remain `NOT VERIFIED` (see [Limitations & Open Security Findings](#limitations--open-security-findings)), and synthetic benchmark results (`is_simulated=True`) are strictly separated from measured hardware/software tests.

---

## Problem Statement

High-density religious gatherings and public venues face acute risks of crowd crushes, water-edge overcrowding, and delayed emergency response. Conventional CCTV monitoring relies on manual operator observation or cloud-persisted video streams, creating both scalability bottlenecks and severe privacy/surveillance risks. Aegis Crowd Safety addresses this gap by combining **edge-only, zero-persistence computer vision** with **calibrated ground-plane density estimation**, **physics-based congestion indicators**, and **congestion-aware pedestrian responder dispatch**.

---

## Objectives & Key Features

- **Privacy-by-Design (0s Raw Frame Persistence)**: Zero facial recognition, zero biometric re-identification, and strict RAM-only frame processing (`bytes | bytearray` in `/edge`, `record: no` in `infra/mediamtx.yml`).
- **Regime-Adaptive Crowd Counting**: Sparse/medium detection via **YOLOX-Nano** (`Apache-2.0`) + **ByteTrack** (`MIT`), with **DM-Count** (`MIT`) interface and `RegimeAdaptiveController` hysteresis switching for dense regimes *(DM-Count live checkpoint inference is `NOT VERIFIED`)*.
- **Hybrid Kalman Occupancy Fusion**: `HybridOccupancyEstimator` fuses signed `TripwireCounter` flow deltas with density snapshots, emitting non-negative occupancy estimates with 95% confidence intervals (`±1.96σ`).
- **Calibrated Ground-Plane Analytics**: 4-point `HomographyCalibrator` projects image foot-points to metric ground coordinates (`x_m`, `y_m`), computes Shoelace polygon area, enforces an `is_calibrated` guard, and classifies density using **Fruin Level of Service (A–F)**.
- **Danger-Zone & Physics Congestion Monitoring**: `DangerZoneMonitor` (`restricted`, `danger`, `water_edge` polygons with dwell-time debounce and cooldown) and `PhysicsCongestionDetector` (`crowd_pressure`, `flow_conflict_ratio`, `density_trend`).
- **Incident Lifecycle & Congestion-Aware Dispatch**: 5-state Incident FSM (`Created -> Notified -> Acknowledged -> Assigned -> Resolved`), `IncidentDeduplicator`, `EscalationEngine`, and `CongestionAwareDispatcher` with OSRM (`foot.lua`) + Haversine fallback.
- **Operator Dashboard & Responder PWA**: Real-time React + Vite Operator Dashboard (`localhost:5173`) over JWT-authenticated WebSockets (`/ws/dashboard`), paired with an offline-capable Responder PWA (`localhost:5174`) featuring explicit GPS consent toggles.

---

## Architecture Overview

Aegis is structured into three tiers (see [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md) for full component tables and Mermaid system/sequence/state diagrams):

1. **Edge Tier (Native Windows)**: Camera adapters (`USBCameraAdapter`, `RTSPCameraAdapter`, `PhoneCameraAdapter`, `SimulatedCameraAdapter`), `YOLOXNanoDetector`, `ByteTracker`, `TripwireCounter`, `HomographyCalibrator`, `HybridOccupancyEstimator`, `DangerZoneMonitor`, `PhysicsCongestionDetector`, and `EdgeVisionPipeline`. Runs natively on Windows for direct `cv2.CAP_DSHOW` USB webcam access without WSL2 passthrough.
2. **Backend Tier (FastAPI + Docker Infra)**: FastAPI (`backend/main.py`) with PBKDF2-HMAC-SHA256 + HS256 JWT auth, 5-role RBAC, WebSocket hub (`/ws/dashboard`), incident/dispatch engines, QR phone pairing (`backend/pairing.py`), and `InMemoryAegisRepository` (default runtime) alongside Dockerized PostgreSQL 16 + PostGIS 3.4, Valkey 8, and OSRM (`infra/docker-compose.yml`).
3. **Frontend Tier**: Operator Dashboard (`dashboard/`) and Responder PWA (`responder-pwa/`).

---

## Technology Stack

All core dependencies are tracked for permissive licensing in [`eval/LICENSE_REGISTRY.md`](./eval/LICENSE_REGISTRY.md) (rejecting AGPL-3.0 Ultralytics YOLO and RSALv2/SSPLv1 Redis):

| Layer | Technology | License |
| :--- | :--- | :--- |
| **Object Detection** | YOLOX-Nano (`models/yolox_nano.onnx`) | Apache-2.0 |
| **Density & Tracking** | DM-Count (interface), ByteTrack | MIT |
| **Inference Runtime** | ONNX Runtime (CPU tested); OpenVINO (optional) | MIT / Apache-2.0 |
| **Backend API** | Python 3.11+, FastAPI, Pydantic v2, Uvicorn | MIT / PSF |
| **Data & Routing Infra** | PostgreSQL 16 + PostGIS 3.4, Valkey 8, OSRM (`foot.lua`) | PostgreSQL / BSD-3-Clause / BSD-2-Clause |
| **Media & LAN TLS** | MediaMTX (`mediamtx.exe`, `record: no`), `mkcert` | MIT / BSD-3-Clause |
| **Frontend & Desktop** | React 18, TypeScript, Vite, Leaflet, Recharts; Tauri v2 (deferred) | MIT / Apache-2.0 |
| **Notifications** | `pywebpush` (VAPID), Telegram Bot API | MPL-2.0 |

---

## Repository Structure

```text
E:\One Man\
├── backend/                  # FastAPI control plane, auth, RBAC, pairing, WebSocket, routes, migrations
│   ├── dispatch/             # OSRM pedestrian router + Haversine fallback + CongestionAwareDispatcher
│   ├── incidents/            # IncidentDeduplicator & EscalationEngine
│   ├── migrations/           # 001_initial_schema.sql (PostgreSQL + PostGIS)
│   ├── notifications/        # Web Push (pywebpush) & Telegram dispatcher
│   └── routes/               # analytics, calibration, cameras, dispatch, incidents, responders, zones
├── dashboard/                # React + TypeScript + Vite Operator Dashboard (port 5173)
├── docs/                     # Architecture, ADRs, evaluation, security findings, privacy, Windows setup
├── edge/                     # Native Windows vision pipeline (camera_adapters, detection, tracking, fusion)
├── eval/                     # LICENSE_REGISTRY.md, phase4_ablation.py, phase6_multicam_bench.py
├── infra/                    # docker-compose.yml (postgres, valkey, osrm), .env.example, mediamtx.yml
├── models/                   # yolox_nano.onnx (Apache-2.0, 3,659,407 bytes)
├── responder-pwa/            # React + TypeScript + Vite Responder PWA + sw.js (port 5174)
├── sim/                      # dispatch_benchmark.py (synthetic OSRM dispatch simulation)
└── tests/                    # Unit & integration pytest suite (83 tests passing in Phase 6)
```

---

## Documentation & Quick-Start Links

- **[INSTALL.md](./INSTALL.md)** — Complete Windows 10/11 setup, dependencies, Docker infra, and verification
- **[USER_GUIDES.md](./USER_GUIDES.md)** — Role-based guides for all 5 RBAC roles and the Incident Lifecycle
- **[CAMERA_SETUP.md](./CAMERA_SETUP.md)** — USB (`CAP_DSHOW`), RTSP/MediaMTX, QR phone pairing, and LAN HTTPS
- **[CALIBRATION.md](./CALIBRATION.md)** — 4-point homography, ROI/Shoelace area, tripwires, danger zones, and Fruin LoS
- **[DEPLOYMENT.md](./DEPLOYMENT.md)** — Local deployment, DB migrations, backups, security checklist, and limitations
- **[REPORT.md](./REPORT.md)** — Full 16-section B.Tech academic capstone report draft
- **[DELIVERY_SUMMARY.md](./DELIVERY_SUMMARY.md)** — Phase 1–7 delivery summary, metrics, open findings, and git history
- **[docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md)** — Detailed architecture and Mermaid diagrams
- **[docs/LOCAL_DEPLOYMENT.md](./docs/LOCAL_DEPLOYMENT.md)** & **[infra/local/LOCAL_DEPLOYMENT.md](./infra/local/LOCAL_DEPLOYMENT.md)** — Local Windows offline deployment (`install_local.ps1`, `start_local.ps1`, `stop_local.ps1`)
- **[docs/PRODUCTION_DEPLOYMENT.md](./docs/PRODUCTION_DEPLOYMENT.md)** & **[docs/DEPLOYMENT_PROVIDER_COMPARISON.md](./docs/DEPLOYMENT_PROVIDER_COMPARISON.md)** — Cloud hosting comparison and production configuration
- **[docs/HYBRID_SYNC_PROTOCOL.md](./docs/HYBRID_SYNC_PROTOCOL.md)** & **[infra/edge/EDGE_DEPLOYMENT.md](./infra/edge/EDGE_DEPLOYMENT.md)** — Outbound edge-to-cloud sync protocol and Windows edge setup
- **[docs/HYBRID_DEPLOYMENT_AUDIT.md](./docs/HYBRID_DEPLOYMENT_AUDIT.md)** & **[docs/PRODUCTION_SECURITY_CHECKLIST.md](./docs/PRODUCTION_SECURITY_CHECKLIST.md)** — Hybrid readiness audit and pre-exposure security checklist

---

## Testing Overview

Per [`docs/EVALUATION.md`](./docs/EVALUATION.md):
- **Automated `pytest` Suite (Phase 6)**: **83 passed, 0 failed, 0 warnings** (32.02s) against `InMemoryAegisRepository`.
- **Frontend Builds & Audits**: `dashboard` and `responder-pwa` `tsc --noEmit`, `vite build`, and `npm audit` (0 production vulnerabilities) passed.
- **Measured Hardware Benchmarks**:
  - Physical USB webcam (`USBCameraAdapter(0)`, `CAP_DSHOW`): **28.69 FPS** end-to-end with YOLOX-Nano + ByteTrack; YOLOX-Nano CPU inference **p50 = 11.61 ms**, **p95 = 14.86 ms**.
  - WebSocket E2E (`/ws/dashboard`, 25 samples): **p50 = 14.606 ms**, **p95 = 18.520 ms**.
- **Simulated Results (`is_simulated=True`)**:
  - `eval/phase6_multicam_bench.py` (real ONNX CPU inference on 1/4/9 simulated streams): **98.36 agg FPS** (10.93 FPS/stream) at 9 streams.
  - `eval/phase4_ablation.py` (900 synthetic steps): Hybrid RMSE **2.0245** vs. Tracking-Only **54.3362** and Density-Only **10.6722**.
  - `sim/dispatch_benchmark.py` (120 synthetic emergencies): Congestion-Aware mean ETA **138.14 s** vs. Nearest-Distance **174.80 s** (**20.97%** simulated reduction).

---

## Limitations & Open Security Findings

- **Security Findings** ([`docs/SECURITY_FINDINGS.md`](./docs/SECURITY_FINDINGS.md)): `SEC-001`–`SEC-011` code-level remediations verified (`91 passed` in `pytest`, including Stage 3 `SEC-007`/`SEC-008`/`SEC-009` regression tests); physical `mkcert` LAN HTTPS and live Valkey distributed rate limiting remain `NOT VERIFIED`.
- **`NOT VERIFIED` Integrations (12 items)** ([`docs/EVALUATION.md`](./docs/EVALUATION.md), [`docs/KNOWN_LIMITATIONS.md`](./docs/KNOWN_LIMITATIONS.md)): Live PostgreSQL/PostGIS CRUD, live OSRM `foot.lua` routing, live RTSP/MediaMTX streams, physical phone LAN HTTPS pairing, physical USB disconnect/reconnect recovery, live DM-Count checkpoint accuracy, live Web Push (`pywebpush`), live Telegram bot delivery, PWA browser offline E2E, real multi-camera physical CPU scaling, real bathing-ghat field accuracy, and `ruff`/`mypy` (unless run locally).
- **Dataset Restrictions**: ShanghaiTech and UCF-QNRF are **non-commercial research only** (`eval/LICENSE_REGISTRY.md`).
