# Aegis Crowd Safety: Privacy-Preserving Real-Time Crowd Density Estimation, Bottleneck Detection, and Responder Dispatch

**B.Tech Final-Year Capstone Project Report (Draft)**

---

## 1. Abstract

High-density public gatherings, particularly Indian bathing ghats during religious festivals, face severe crowd-crush and water-edge safety hazards. Existing video surveillance systems either rely on manual operator monitoring or persist raw video streams, introducing scalability limits and privacy risks. This capstone project presents **Aegis Crowd Safety**, a three-tier, privacy-by-design prototype combining edge-only computer vision, calibrated ground-plane analytics, and congestion-aware emergency responder dispatch. On the edge tier, `YOLOXNanoDetector` (`models/yolox_nano.onnx`, Apache-2.0) and `ByteTracker` (MIT) extract ephemeral person bounding boxes and trajectories strictly in RAM (`0s` disk persistence, zero facial recognition or biometrics). A 4-point `HomographyCalibrator` projects foot-points to metric ground coordinates for Shoelace area density estimation, Fruin Level of Service (A–F) classification, `DangerZoneMonitor` intrusion alerts, and deterministic `PhysicsCongestionDetector` early warnings. A `HybridOccupancyEstimator` (1D Kalman filter) fuses `TripwireCounter` flow deltas with density snapshots, while `RegimeAdaptiveController` manages hysteresis switching toward a `DMCountONNXEstimator` interface for dense regimes. The backend tier (FastAPI) provides PBKDF2 + HS256 JWT authentication, 5-role RBAC, a WebSocket hub (`/ws/dashboard`), `IncidentDeduplicator`, `EscalationEngine`, and `CongestionAwareDispatcher` (OSRM `foot.lua` with Haversine fallback), serving a React + TypeScript Operator Dashboard and an offline-capable Responder PWA. Verification in Phase 6 achieved **83 passed `pytest` tests (0 failed, 0 warnings)** against `InMemoryAegisRepository`, **28.69 FPS** end-to-end on a physical USB webcam (`USBCameraAdapter(0)`, `CAP_DSHOW`) with **11.61 ms (p50)** YOLOX-Nano CPU inference, and **14.606 ms (p50)** WebSocket telemetry latency. Synthetic simulations (`is_simulated=True`) demonstrated a **2.0245** hybrid RMSE in 900-step occupancy ablation and a **20.97%** simulated ETA reduction in 120-emergency dispatch benchmarks. Twelve external/field integrations remain `NOT VERIFIED` and three Medium security findings (`SEC-007`, `SEC-008`, `SEC-009`) remain open, establishing clear boundaries between the verified capstone prototype and future production deployment.

---

## 2. Introduction

Large-scale public gatherings in India—such as bathing ghats during Kumbh Mela and Makar Sankranti—concentrate thousands of pedestrians into constrained corridors, stepped embankments, and water-edge zones. Under high density, localized bottlenecks can rapidly escalate into crowd turbulence and fatal crushes. Effective crowd safety management requires timely, quantitative situational awareness (density in `persons/m²`, flow conflicts, and water-edge intrusions) coupled with rapid, congestion-aware routing of security, medical, and volunteer responders. At the same time, deploying continuous video analytics in public spaces must uphold data minimization and privacy principles, including the **Indian Digital Personal Data Protection (DPDP) Act, 2023**, by avoiding persistent raw video storage or biometric identification.

---

## 3. Problem Statement

Conventional venue monitoring relies on human operators watching raw CCTV feeds or deploying cloud-hosted video analytics that record and retain identifiable footage. This creates three core problems:
1. **Delayed & Uncalibrated Situational Awareness**: Raw pixel counts without ground-plane homography calibration cannot measure physical crowd density (`persons/m²`) or Fruin Level of Service.
2. **Privacy & Surveillance Liability**: Storing raw video frames or using facial/biometric re-identification creates severe data-breach and regulatory risks.
3. **Static Emergency Dispatch**: Nearest-distance responder assignment ignores crowd congestion along pedestrian paths, delaying medical and security intervention during bottlenecks.

---

## 4. Objectives

1. Design and implement a **privacy-by-design** edge vision pipeline with **0-second raw frame persistence** (RAM-only), zero face recognition, and zero biometric re-identification.
2. Implement **regime-adaptive crowd estimation** combining `YOLOX-Nano` + `ByteTrack` + `TripwireCounter` with a `HybridOccupancyEstimator` (1D Kalman filter) and `DM-Count` dense-regime interface.
3. Enforce **calibrated ground-plane analytics** via 4-point `HomographyCalibrator`, Shoelace polygon area, Fruin LoS (A–F), `DangerZoneMonitor`, and `PhysicsCongestionDetector`.
4. Build a **FastAPI control plane** with 5-role RBAC, 5-state Incident FSM, `IncidentDeduplicator`, `EscalationEngine`, `CongestionAwareDispatcher`, and real-time `/ws/dashboard` streaming.
5. Deliver an **Operator Dashboard** and **Responder PWA** with explicit GPS consent controls and offline action queueing.
6. Conduct rigorous **automated testing, hardware inference benchmarking, security auditing, and transparent reporting** separating measured results from `SIMULATED` and `NOT VERIFIED` scope.

---

## 5. Literature Review

The technical design of Aegis builds on established computer vision, pedestrian traffic engineering, and spatial routing components documented in the repository:

- **YOLOX (YOLOX-Nano)**: Anchor-free object detector selected under the permissive Apache-2.0 license (`models/yolox_nano.onnx`), avoiding AGPL-3.0 copyleft restrictions of Ultralytics YOLO variants (`[CITATION VERIFICATION REQUIRED]` for formal YOLOX paper metadata).
- **ByteTrack**: Multi-object tracking algorithm using two-stage IoU association (high-confidence and low-confidence detections) to maintain ephemeral in-RAM track IDs and velocity vectors (`[CITATION VERIFICATION REQUIRED]`).
- **DM-Count**: Distribution-matching crowd counting model (MIT license) designed for high-density scenes where bounding-box detectors saturate (`[CITATION VERIFICATION REQUIRED]`).
- **Fruin Level of Service (LoS A–F)**: Pedestrian space-density classification thresholds (`< 0.31` to `≥ 2.17 persons/m²`) used to interpret physical crowd congestion (`[CITATION VERIFICATION REQUIRED]`).
- **Crowd Counting Benchmarks (ShanghaiTech Part A/B, UCF-QNRF)**: Standard academic crowd-counting datasets; restricted to **non-commercial research only** (`eval/LICENSE_REGISTRY.md`) and noted for domain gap relative to oblique, water-glare bathing-ghat scenes (`[CITATION VERIFICATION REQUIRED]`).
- **OSRM & PostGIS**: Open Source Routing Machine (`foot.lua` MLD pedestrian routing, BSD-2-Clause) and PostGIS spatial indexing for geospatial zone and responder routing.

---

## 6. Existing System

Existing crowd monitoring setups at public venues typically exhibit:
- **Manual CCTV Walls**: High cognitive load on operators, no automated density (`p/m²`) or flow-conflict alerts.
- **Disk-Persisted Video**: Continuous NVR/cloud recording creates privacy exposure and high storage overhead.
- **Unrestricted Licensing or Cloud Lock-In**: Many off-the-shelf vision pipelines rely on AGPL-3.0 detectors or proprietary cloud APIs unsuitable for local, air-gapped, or permissive-license deployments.
- **Distance-Only Dispatch**: Responders are dispatched by straight-line proximity without accounting for crowd-density slowdown.

---

## 7. Proposed System

**Aegis Crowd Safety** proposes a local-first, three-tier architecture:
- **Native Windows Edge Tier**: Direct USB (`cv2.CAP_DSHOW`), RTSP (MediaMTX `record: no`), and LAN HTTPS phone ingest (`640px @ 2 Hz`) processed strictly in RAM.
- **Permissive-License ML Stack**: `YOLOX-Nano` (Apache-2.0) + `ByteTrack` (MIT) + `DM-Count` interface (MIT) + `ONNX Runtime` (MIT).
- **Calibrated Metric Analytics**: `HomographyCalibrator` enforces `is_calibrated` before reporting density (`p/m²`), Fruin LoS, `DangerZoneMonitor` alerts, and `PhysicsCongestionDetector` warnings.
- **FastAPI Control Plane & Dual Frontends**: 5-role RBAC, 5-state Incident FSM, `CongestionAwareDispatcher`, Leaflet/Recharts Operator Dashboard, and consent-gated Responder PWA.

---

## 8. Architecture and Methodology

As detailed in [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md):
1. **Edge Pipeline (`EdgeVisionPipeline`)**: Captures `FramePacket` (`bytes | bytearray`) into a `BoundedFrameQueue` (max 4 frames, drop-oldest) with `CPUAwareScheduler` (`psutil` throttling).
2. **Detection & Tracking**: `YOLOXNanoDetector` resizes frames to 416×416 (pad 114), decodes strides 8/16/32, filters `class_id == 0` (conf ≥ 0.25), and applies greedy IoU NMS (0.45). `ByteTracker` performs two-stage IoU matching (`≥ 0.5`, `≥ 0.1`) with constant-velocity smoothing (`α = 0.65`, decay `0.9`).
3. **Hybrid Kalman Fusion (`HybridOccupancyEstimator`)**: Predicts occupancy `x̂ = max(0, x̂ + (in − out))` (`Q = 0.5`) from `TripwireCounter` and updates with density snapshots (`R = 4.0`), reporting 95% CI (`±1.96√P`).
4. **Regime Switching (`RegimeAdaptiveController`)**: Hysteresis switching (`θ_high = 0.72 p/m²` over window 3; `θ_low = 0.43 p/m²` over window 5).
5. **Backend & Dispatch**: FastAPI v0.3.0 with `InMemoryAegisRepository` (active default), `IncidentDeduplicator` (50 m, 300 s), `EscalationEngine` (60s / 180s / 300s), and `CongestionAwareDispatcher` (`eta_adjusted = eta_base × (1 + 0.3 × density_p_m2)`).

---

## 9. Implementation

- **Edge (`edge/`)**: `camera_adapters/` (`base.py`, `usb.py`, `rtsp.py`, `phone.py`, `simulated.py`, `manager.py`), `detection/yolox_onnx.py`, `tracking/bytetrack.py`, `density/dm_count_onnx.py`, `fusion/` (`homography.py`, `hybrid_estimator.py`, `regime_switcher.py`, `danger_zones.py`), and `telemetry/pipeline.py`.
- **Backend (`backend/`)**: `main.py`, `auth.py`, `config.py`, `contracts.py`, `database.py`, `middleware.py`, `pairing.py`, `telemetry_ingest.py`, `ws.py`, `routes/` (`analytics.py`, `calibration.py`, `cameras.py`, `dispatch.py`, `incidents.py`, `responders.py`, `zones.py`), `incidents/dedup_and_escalation.py`, `dispatch/osrm_router.py`, `notifications/dispatcher.py`, and `migrations/001_initial_schema.sql`.
- **Frontends (`dashboard/`, `responder-pwa/`)**: React 18 + TypeScript + Vite applications (`VenueMap`, `CameraWall`, `KpiStrip`, `IncidentPanel`, `AnalyticsPanel`, `CalibrationModal`, and PWA offline queue + `sw.js`).

---

## 10. Experimental Setup

- **Hardware Platform**: Windows 11 host, 16 logical CPUs, 15.65 GB RAM, physical USB webcam (`USBCameraAdapter(0)`, `cv2.CAP_DSHOW`), CPU ONNX Runtime (`models/yolox_nano.onnx`, SHA-256 `C789161ED43C8269FCD4E67C67EEEB4E80C622DA2EB296A20BC6007BD18A0B7D`).
- **Software Verification**: `pytest` suite (`tests/unit/`, `tests/integration/`) against `InMemoryAegisRepository`; `tsc --noEmit`, `vite build`, and `npm audit` on `dashboard` and `responder-pwa`.
- **Simulation Harnesses (`is_simulated=True`)**: `eval/phase4_ablation.py` (900 synthetic steps, `seed=42`), `sim/dispatch_benchmark.py` (120 synthetic emergencies, `seed=42`, `route_source="simulated_osrm_model"`), and `eval/phase6_multicam_bench.py` (1, 4, and 9 `SimulatedCameraAdapter` streams with real ONNX CPU inference).

---

## 11. Results and Evaluation

All metrics below are reproduced verbatim from [`docs/EVALUATION.md`](./docs/EVALUATION.md):

### 11.1 Measured Software & Hardware Results
- **Phase 6 Automated `pytest` Suite**: **83 passed, 0 failed, 0 warnings** (32.02s) against `InMemoryAegisRepository`.
- **Frontend Checks**: `dashboard` and `responder-pwa` `tsc --noEmit`, `vite build`, and `npm audit` (**0 production vulnerabilities**) passed. Phase 3 browser check rendered **4 zone polygons** and **3 cameras** with **0 console/API errors**.
- **Physical USB Webcam (`USBCameraAdapter(0)`, `CAP_DSHOW`)**:
  - Capture-only baseline: 60/60 frames, **29.98 FPS**, `p50 = 32.53 ms`.
  - USB + YOLOX-Nano + ByteTrack: 57/60 frames processed (3 scheduler-skipped, 0 queue drops), **28.69 FPS**, inference **`p50 = 11.61 ms`**, **`p95 = 14.86 ms`**, avg CPU **70.6%**, avg RSS **220.60 MB**.
- **WebSocket Telemetry E2E (`/ws/dashboard`, 25 samples)**: **`p50 = 14.606 ms`**, **`p95 = 18.520 ms`**.
- **Simulated Camera API Burst Ingest**: 9 simulated streams, 45 requests total, all **HTTP 202**, **0 frame files written to disk**.

### 11.2 Simulated Results (`is_simulated=True`)
- **Multi-Camera CPU Scalability (`eval/phase6_multicam_bench.py`, simulated streams + real ONNX CPU)**:
  - 1 stream: **96.12 FPS/stream** (`96.12 agg FPS`), `p50 = 10.31 ms`, `p95 = 11.89 ms`, CPU `72.90%`, RSS `128.52 MB`.
  - 4 streams: **25.30 FPS/stream** (`101.20 agg FPS`), `p50 = 9.63 ms`, `p95 = 11.98 ms`, CPU `73.88%`, RSS `128.82 MB`.
  - 9 streams: **10.93 FPS/stream** (`98.36 agg FPS`), `p50 = 9.85 ms`, `p95 = 12.60 ms`, CPU `73.39%`, RSS `128.85 MB`.
- **Occupancy Fusion Ablation (`eval/phase4_ablation.py`, `SIMULATED`, 900 steps)**:
  - Tracking-Only RMSE: `54.3362` | Density-Only RMSE: `10.6722` | **Hybrid RMSE: `2.0245`**
  - Final Drift: `1.0010` | 95% CI Coverage: `96.11%` | Simulated Adaptive Regime Compute Savings: `49.5%`.
- **Congestion-Aware Dispatch (`sim/dispatch_benchmark.py`, `SIMULATED`, 120 emergencies)**:
  - Nearest-Distance Mean ETA: `174.80 s` | Congestion-Aware Mean ETA: `138.14 s` (**20.97% simulated reduction**).

---

## 12. Security and Privacy

Per [`docs/SECURITY_FINDINGS.md`](./docs/SECURITY_FINDINGS.md) and [`docs/privacy.md`](./docs/privacy.md):
- **Privacy Controls**: Zero face recognition, zero biometrics, `0s` raw frame persistence (`record: no` in `infra/mediamtx.yml`), consent-gated responder GPS (`lat`/`lon` cleared when `gps_consent=False`), and engineering alignment with the **Indian DPDP Act, 2023** *(not a formal legal certification)*.
- **Resolved Security Findings (8 of 11)**:
  - `SEC-001` (Critical, **FIXED**): JWT handshake on `/ws/dashboard` (`WS_1008_POLICY_VIOLATION`).
  - `SEC-002` (High, **FIXED**): IDOR ownership guard on responder availability/location routes.
  - `SEC-003` (High, **FIXED**): SSRF fix removing caller-supplied `osrm_base_url`.
  - `SEC-004` (High, **FIXED**): `AEGIS_ENV=production` rejects default JWT secret and disables dev seed users.
  - `SEC-005` (Medium, **FIXED/IMPLEMENTED**): Single-process `SlidingWindowRateLimiter` (20 req/60s on login).
  - `SEC-006` (Medium, **FIXED/IMPLEMENTED**): `SecurityHeadersMiddleware` (`nosniff`, `DENY`, `no-referrer`, `no-store`).
  - `SEC-010` (Low, **FIXED**): Rejects future GPS timestamps (`> +30s`).
  - `SEC-011` (Low, **FIXED**): Camera reconnect route hygiene.
- **Open Security Findings (3 Medium — OPEN)**:
  - `SEC-007`: Responder PWA JWT stored in `window.localStorage`.
  - `SEC-008`: Phone pairing LAN HTTPS not enforced by FastAPI; `PairingTokenStore` lacks background pruning.
  - `SEC-009`: Full request-body read into RAM before `MAX_FRAME_BYTES` (10 MiB) check.

---

## 13. Limitations

1. **12 `NOT VERIFIED` Integrations**: Live PostgreSQL/PostGIS CRUD, live OSRM `foot.lua` routing, live RTSP/MediaMTX streams, physical phone LAN HTTPS pairing, physical USB disconnect/reconnect recovery, live DM-Count checkpoint accuracy, live Web Push (`pywebpush`), live Telegram bot delivery, PWA browser offline E2E, real multi-camera physical CPU scaling, real bathing-ghat field accuracy, and `ruff`/`mypy` (unless run locally).
2. **In-Memory Default State**: Repository, rate limiter, and pairing store are process-local RAM structures.
3. **Dataset Domain Gap & Licensing**: ShanghaiTech and UCF-QNRF are non-commercial only and do not capture oblique bathing-ghat water glare or monsoon occlusion.

---

## 14. Conclusion

Aegis Crowd Safety demonstrates an end-to-end, privacy-preserving crowd safety prototype on Windows, achieving real-time CPU person detection (**28.69 FPS** on USB webcam), calibrated ground-plane analytics, 5-role RBAC, and WebSocket-driven situational awareness with **83 passing tests**. By strictly separating measured results from synthetic simulations (`is_simulated=True`) and documenting all 12 `NOT VERIFIED` integrations and 3 open Medium security findings, the project establishes a transparent, reproducible engineering baseline.

---

## 15. Future Work

*(Clearly separated from implemented capstone contributions)*
- Wire and verify live `PostgresPostGISRepository`, `OSRMClient` (`foot.lua`), `mediamtx.exe` RTSP streams, `pywebpush`, and Telegram Bot API in controlled hardware trials.
- Remediate `SEC-007` (`HttpOnly` cookies/BFF), `SEC-008` (TLS enforcement + token pruning), `SEC-009` (streaming upload size guard), and Valkey-backed distributed rate limiting.
- Benchmark and validate a commercially permissible dense-crowd model (or DM-Count checkpoint) on oblique, water-edge scenes.
- Package the Operator Dashboard via Tauri v2 and explore OpenVINO iGPU/NPU acceleration.

---

## 16. References

1. Aegis Crowd Safety Repository Documentation: [`docs/ARCHITECTURE.md`](./docs/ARCHITECTURE.md), [`docs/EVALUATION.md`](./docs/EVALUATION.md), [`docs/SECURITY_FINDINGS.md`](./docs/SECURITY_FINDINGS.md), [`docs/KNOWN_LIMITATIONS.md`](./docs/KNOWN_LIMITATIONS.md), [`docs/privacy.md`](./docs/privacy.md), [`eval/LICENSE_REGISTRY.md`](./eval/LICENSE_REGISTRY.md).
2. YOLOX-Nano ONNX Release (`Apache-2.0`): `https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx` (`[CITATION VERIFICATION REQUIRED]` for formal academic paper).
3. ByteTrack (`MIT` License) — `[CITATION VERIFICATION REQUIRED]` for formal academic paper.
4. DM-Count (`MIT` License) — `[CITATION VERIFICATION REQUIRED]` for formal academic paper.
5. Fruin Level of Service (1971) — `[CITATION VERIFICATION REQUIRED]` for formal bibliographic reference.
6. ShanghaiTech & UCF-QNRF Crowd Counting Datasets — `[CITATION VERIFICATION REQUIRED]` (non-commercial research only per `eval/LICENSE_REGISTRY.md`).
7. Infrastructure Software: FastAPI (`MIT`), ONNX Runtime (`MIT`), OpenVINO (`Apache-2.0`), PostgreSQL/PostGIS, Valkey 8 (`BSD-3-Clause`), OSRM (`BSD-2-Clause`), MediaMTX (`MIT`), `mkcert` (`BSD-3-Clause`), `pywebpush` (`MPL-2.0`).
