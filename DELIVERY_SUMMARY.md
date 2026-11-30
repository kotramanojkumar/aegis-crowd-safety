# Aegis Crowd Safety — Delivery Summary

This document summarizes the completed B.Tech capstone prototype across **Phases 1–7**, including implemented features, verified vs. simulated metrics, open security findings, unverified integrations, and repository commit history.

> [!IMPORTANT]
> **Prototype Status**: Aegis Crowd Safety is a **B.Tech capstone prototype**, not a production-ready system. Synthetic results (`is_simulated=True`) and `NOT VERIFIED` integrations are explicitly separated below.

---

## 1. Completed Phases (Phases 1–7)

- **Phase 1 — Foundation & Contracts**: Architecture Decision Records (`docs/DECISIONS.md`), privacy architecture (`docs/privacy.md`), license registry (`eval/LICENSE_REGISTRY.md`), Pydantic v2 contracts (`backend/contracts.py`), and PostgreSQL/PostGIS schema (`backend/migrations/001_initial_schema.sql`).
- **Phase 2 — Edge Vision & Pairing**: `CameraAdapter` protocol (`USBCameraAdapter` with `CAP_DSHOW`, `RTSPCameraAdapter`, `PhoneCameraAdapter`, `SimulatedCameraAdapter`), `YOLOXNanoDetector` (`models/yolox_nano.onnx`), `ByteTracker`, `TripwireCounter`, `EdgeVisionPipeline`, and QR pairing (`backend/pairing.py`).
- **Phase 3 — Backend APIs, WebSocket & Frontends**: FastAPI v0.3.0 routes (`zones`, `cameras`, `incidents`, `responders`, `analytics`), `/ws/dashboard` WebSocket hub, React + Vite Operator Dashboard (`VenueMap`, `CameraWall`, `KpiStrip`, `IncidentPanel`, `AnalyticsPanel`), and Responder PWA (`responder-pwa/`).
- **Phase 4 — Hybrid Fusion & Homography**: `HomographyCalibrator` (4-point homography, Shoelace area, Fruin LoS A–F), `CalibrationModal`, `HybridOccupancyEstimator` (1D Kalman filter), `RegimeAdaptiveController`, `DMCountONNXEstimator` interface, and `eval/phase4_ablation.py`.
- **Phase 5 — Danger Zones, Escalation & Dispatch**: `DangerZoneMonitor`, `PhysicsCongestionDetector`, `IncidentDeduplicator`, `EscalationEngine`, `CongestionAwareDispatcher` (OSRM + Haversine fallback), `NotificationDispatcher`, PWA offline queue, and `sim/dispatch_benchmark.py`.
- **Phase 6 — Security Hardening & Benchmarks**: WebSocket JWT auth (`SEC-001`), responder IDOR guard (`SEC-002`), SSRF fix (`SEC-003`), production secret/seed guards (`SEC-004`), `SlidingWindowRateLimiter` (`SEC-005`), `SecurityHeadersMiddleware` (`SEC-006`), GPS skew guard (`SEC-010`), reconnect hygiene (`SEC-011`), and `eval/phase6_multicam_bench.py`.
- **Phase 7 — Documentation & Handover**: Consolidated documentation suite (`README.md`, `INSTALL.md`, `USER_GUIDES.md`, `CAMERA_SETUP.md`, `CALIBRATION.md`, `DEPLOYMENT.md`, `REPORT.md`, `DELIVERY_SUMMARY.md`).

---

## 2. Actual Verification Results (Measured)

Per [`docs/EVALUATION.md`](./docs/EVALUATION.md):
- **Phase 6 `pytest` Run**: **83 passed, 0 failed, 0 warnings** (32.02s) against `InMemoryAegisRepository`.
  - Progression: Phase 2 (`40 passed`) → Phase 3 (`46 passed`) → Phase 4 (`62 passed`) → Phase 5 (`78 passed`) → Phase 6 (`83 passed`).
- **Frontend Typechecks, Builds & Audits**: `dashboard` and `responder-pwa` `tsc --noEmit`, `vite build`, and `npm audit` (**0 production vulnerabilities**) passed. Phase 3 browser check verified **4 zone polygons** and **3 cameras** with **0 console/API errors**.
- **Physical USB Webcam (`USBCameraAdapter(0)`, `CAP_DSHOW`)**:
  - Capture-only baseline: **29.98 FPS** (`p50 = 32.53 ms`, 60/60 frames).
  - USB + YOLOX-Nano + ByteTrack: **28.69 FPS** (57/60 frames, 3 skipped, 0 dropped), inference **`p50 = 11.61 ms`**, **`p95 = 14.86 ms`**, avg CPU **70.6%**, avg RSS **220.60 MB**.
- **WebSocket Telemetry E2E (`/ws/dashboard`, 25 samples)**: **`p50 = 14.606 ms`**, **`p95 = 18.520 ms`**.
- **Camera API Burst Ingest**: 9 simulated streams, 45 requests, all **HTTP 202**, **0 frame files written to disk**.

---

## 3. Simulated Results (`is_simulated=True`)

- **Multi-Camera CPU Benchmark (`eval/phase6_multicam_bench.py`, simulated streams + real `yolox_nano.onnx` CPU)**:
  - 1 stream: **96.12 FPS/stream** (`96.12 agg FPS`), `p50 = 10.31 ms`, `p95 = 11.89 ms`.
  - 4 streams: **25.30 FPS/stream** (`101.20 agg FPS`), `p50 = 9.63 ms`, `p95 = 11.98 ms`.
  - 9 streams: **10.93 FPS/stream** (`98.36 agg FPS`), `p50 = 9.85 ms`, `p95 = 12.60 ms`.
- **Occupancy Fusion Ablation (`eval/phase4_ablation.py`, 900 synthetic steps)**:
  - Tracking-Only RMSE `54.3362`, Density-Only RMSE `10.6722`, **Hybrid RMSE `2.0245`**, Final Drift `1.0010`, 95% CI Coverage `96.11%`, Simulated Adaptive Regime Compute Savings `49.5%`.
- **Congestion-Aware Dispatch (`sim/dispatch_benchmark.py`, 120 synthetic emergencies)**:
  - Nearest-Distance Mean ETA `174.80 s` vs. Congestion-Aware Mean ETA `138.14 s` (**20.97% simulated reduction**).

---

## 4. Remaining Open Security Findings (`SEC-007`, `SEC-008`, `SEC-009`)

Per [`docs/SECURITY_FINDINGS.md`](./docs/SECURITY_FINDINGS.md) (8 fixed, **3 Medium OPEN**):
1. **`SEC-007` (Medium — OPEN)**: Responder PWA JWT stored in `window.localStorage` (`responder-pwa/src/api/client.ts`).
2. **`SEC-008` (Medium — OPEN)**: Phone pairing LAN HTTPS termination not enforced by FastAPI; `PairingTokenStore` lacks background pruning of expired tokens/sessions (`backend/pairing.py`).
3. **`SEC-009` (Medium — OPEN)**: Full request-body read (`upload.read()` / `request.body()`) occurs before `MAX_FRAME_BYTES` (10 MiB) check (`backend/pairing.py`).

---

## 5. Complete `NOT VERIFIED` Integrations List (12 Items)

1. **Live PostgreSQL/PostGIS full CRUD behavior** (tests ran against `InMemoryAegisRepository`).
2. **Live OSRM routing** (`osrm-backend` / `foot.lua` container integration).
3. **MediaMTX and RTSP live-stream integration** (`mediamtx.exe` / `RTSPCameraAdapter`).
4. **Physical phone camera pairing and LAN HTTPS** (`mkcert` TLS end-to-end smartphone capture).
5. **Physical USB disconnect/reconnect recovery**.
6. **Actual DM-Count checkpoint inference and real-world crowd-count accuracy** (ShanghaiTech / UCF-QNRF MAE & RMSE).
7. **Live Web Push delivery** (`pywebpush` / VAPID to browser/device).
8. **Live Telegram bot delivery** (Telegram Bot API alerts).
9. **PWA browser offline end-to-end verification**.
10. **Real multi-camera physical deployment and CPU scaling** (Phase 6 used simulated streams).
11. **Real bathing-ghat or venue field accuracy** (glare, low-light, monsoon, dense occlusion).
12. **`ruff` and `mypy`** (unless actually run locally and observed passing).

---

## 6. Repository Commit History (`git log --oneline`)

```text
fc27d6d feat(phase-6): harden WebSocket auth, RBAC/IDOR, SSRF, rate limiting, security headers, and multi-cam benchmarks
4c755b2 feat(phase-5): implement danger zones, incident escalation, congestion-aware dispatch, and PWA offline queue
8016d48 test(phase-4): add Kalman edge-case and homography physical-distance audit tests
d6ef154 feat(phase-4): implement hybrid Kalman occupancy, DM-Count ONNX, homography calibration, and ablations
50059d0 fix(phase-3): resolve VenueMap coordinates, CameraWall badge, PWA contracts, and gitignore
d6e8f7d feat(phase-3): implement operational backend APIs, WebSocket hub, dashboard, and responder PWA
b18d10b feat(phase-2): implement edge camera adapters, YOLOX-Nano ONNX, ByteTrack, and pairing
b868a7f feat(phase-1): establish Aegis foundation, contracts, schemas, skills, and docs
326066c chore: initialize autonomous multi-agent workspace configuration
```

---

## 7. Setup Instructions & Known Limitations

- Follow **[INSTALL.md](./INSTALL.md)** for full Windows 10/11 environment setup, `yolox_nano.onnx` SHA-256 verification, Docker Compose (`postgres`, `valkey`, `osrm`), and startup commands.
- Review **[docs/KNOWN_LIMITATIONS.md](./docs/KNOWN_LIMITATIONS.md)** for single-process in-memory constraints, dataset domain gaps, non-commercial dataset restrictions (ShanghaiTech, UCF-QNRF), and deferred features (Valkey pub/sub scaling, Tauri v2 packaging, OpenVINO tuning, automated cross-camera calibration).

---

## 8. Final Handover Checklist

- [x] `README.md` — Project overview, architecture, stack, structure, quick-start links, test/limitation summary
- [x] `INSTALL.md` — Clean-clone Windows 10/11 setup, dependencies, Docker infra, verification, troubleshooting
- [x] `USER_GUIDES.md` — Role-based guides for all 5 RBAC roles, 5-state Incident FSM, Responder PWA workflow
- [x] `CAMERA_SETUP.md` — USB (`CAP_DSHOW`), RTSP/MediaMTX, QR phone pairing, `mkcert` LAN HTTPS, `NOT VERIFIED` notices
- [x] `CALIBRATION.md` — Homography, Shoelace ROI, tripwires, danger zones, Fruin LoS A–F, `is_calibrated` guard
- [x] `DEPLOYMENT.md` — Local deployment, migrations, backups, security checklist, non-production warning
- [x] `REPORT.md` — 16-section academic B.Tech capstone report draft
- [x] `DELIVERY_SUMMARY.md` — Phase 1–7 delivery summary, metrics, open findings, 12 `NOT VERIFIED` items, git history
