# Aegis Crowd Safety — Capstone Report, IEEE Research Paper Skeleton & Presentation Outline

> **Evidence & Verification Notice**: All performance, latency, throughput, and accuracy claims in this document are strictly grounded in [docs/EVAL_RESULTS.md](./EVAL_RESULTS.md) and [docs/metrics.md](./metrics.md). As recorded in `docs/EVAL_RESULTS.md`, **no hardware benchmarks have been logged yet** (`Status: NO BENCHMARKS HAVE BEEN RUN YET.`). All targets in `docs/metrics.md` are **UNVERIFIED**, all outputs from `eval/phase4_ablation.py`, `eval/phase6_multicam_bench.py`, and `sim/dispatch_benchmark.py` are **SIMULATED** (`is_simulated=True`), and real bathing-ghat field accuracy and live OSRM field performance are **NOT VERIFIED**.

---

## Part I: B.Tech CSE Capstone Report (Chapters 1–7)

### Chapter 1: Introduction

#### 1.1 Problem Statement
High-density public gatherings—such as riverfront bathing ghats, religious processions, transit concourses, and festival grounds—experience rapid spatial-temporal transitions from sparse pedestrian flow to dangerous crowd compression. Conventional CCTV surveillance systems rely on manual operator monitoring and centralized video storage, which suffer from three critical limitations:
1. **Detection saturation**: Bounding-box person detectors degrade when crowd density exceeds separation thresholds, while running dense density-map estimators continuously wastes CPU budget during sparse periods.
2. **Delayed and congestion-blind dispatch**: Standard responder dispatch selects the nearest responder by Euclidean or static road distance without accounting for crowd-induced corridor blockages or water-edge proximity.
3. **Privacy and biometric liability**: Persisting raw video streams or applying facial recognition/re-identification introduces severe data-protection risks and regulatory non-compliance.

#### 1.2 Motivation
Aegis Crowd Safety is designed to prevent crowd crushes, bottlenecks, and water-edge drownings using commodity edge hardware (Windows 10/11 laptops or mini-PCs with USB/RTSP cameras and ad-hoc LAN mobile phone cameras) while maintaining **zero-second (0s) raw frame persistence** and **permissive open-source licensing** throughout the production stack.

#### 1.3 Objectives
- **O1 — Privacy-by-Design Edge Processing**: Process all video frames strictly in RAM (`0s` disk persistence, `record: no` in MediaMTX), with zero facial recognition, gait recognition, or cross-camera person re-identification.
- **O2 — Hybrid & Regime-Adaptive Crowd Estimation**: Combine sparse detection/tracking (`YOLOX-Nano` + `ByteTrack`) with dense density estimation (`DM-Count`) via a hysteresis `RegimeAdaptiveController` and a 1D Kalman `HybridOccupancyEstimator`.
- **O3 — Ground-Plane Physics Congestion & Danger-Zone Detection**: Project foot points onto calibrated ground-plane metric coordinates (`(x_m, y_m)`) to detect restricted/danger zone intrusions and water-edge density breaches using deterministic physics indicators.
- **O4 — Congestion-Aware Responder Dispatch**: Route field responders using self-hosted `OSRM` (`foot.lua` pedestrian profile) with Haversine fallback, congestion penalty scoring, incident deduplication, and multi-channel alerting (Web Push + Telegram).
- **O5 — Reproducible Evaluation & Verification**: Provide deterministic simulation and ablation harnesses (`eval/phase4_ablation.py`, `eval/phase6_multicam_bench.py`, `sim/dispatch_benchmark.py`) with strict separation between `SIMULATED`, `MEASURED`, and `NOT VERIFIED` claims.

#### 1.4 Scope & Report Organization
Chapters 2–7 cover the literature and licensing review, system architecture and privacy-by-design, mathematical methodology, software implementation, experimental evaluation and ablations, and conclusions with future work.

---

### Chapter 2: Literature & Licensing Review

#### 2.1 Crowd Counting & Density Estimation
- **Detection-Based Counting (YOLOX-Nano)**: Anchor-free single-stage object detection (`Apache-2.0`) provides individual bounding boxes and foot-point coordinates in sparse-to-medium scenes. Selected over Ultralytics YOLO (`AGPL-3.0`) to avoid strong network copyleft obligations (`eval/LICENSE_REGISTRY.md`).
- **Density-Map Estimation (DM-Count)**: Distribution Matching for Crowd Counting (`MIT`) estimates spatial density maps in high-density crowds where bounding-box detectors saturate due to occlusion.

#### 2.2 Multi-Object Tracking & Flow Estimation
- **ByteTrack**: Associates high- and low-confidence detections (`MIT`) using Kalman motion prediction. In Aegis, track IDs are ephemeral per-camera integers held strictly in RAM to compute short-window crowd flow and tripwire crossings without cross-camera re-identification.

#### 2.3 Pedestrian Routing & Responder Dispatch
- **OSRM (`osrm-backend`, `BSD-2-Clause`)**: Self-hosted contraction/MLD routing engine configured with the pedestrian `foot.lua` profile, paired with Haversine fallback (`backend/dispatch/osrm_router.py`) when OSRM is unreachable.

#### 2.4 Software License & Dataset Compliance
Per `eval/LICENSE_REGISTRY.md`:
- **Approved Production Stack**: `YOLOX-Nano` (`Apache-2.0`, `models/yolox_nano.onnx`, 3,659,407 bytes), `DM-Count` (`MIT`), `ByteTrack` (`MIT`), `ONNX Runtime` (`MIT`), `OpenVINO` (`Apache-2.0`), `Tauri v2` (`MIT / Apache-2.0`), `Valkey 8` (`BSD-3-Clause`, chosen over `Redis` `RSALv2/SSPLv1`), `OSRM` (`BSD-2-Clause`), `MediaMTX` (`MIT`), `mkcert` (`BSD-3-Clause`), and `pywebpush` (`MPL-2.0`, unmodified external dependency).
- **Rejected Components**: Ultralytics YOLO (`AGPL-3.0`) and Redis 7.4+ (`RSALv2 / SSPLv1`).
- **Dataset Restrictions**: `ShanghaiTech` (Part A & B) and `UCF-QNRF` are **non-commercial research only**—prohibited for commercial training or weight redistribution.

---

### Chapter 3: System Architecture & Privacy-by-Design

#### 3.1 Hybrid Native Windows + Docker Topology
Per `docs/DECISIONS.md` (ADR-002), Docker Desktop on Windows runs inside a WSL2 VM that cannot natively access USB UVC webcams without `usbipd-win` workarounds. Therefore:
- **Native Windows Host**: Runs `/edge` (Python inference & ingest worker) and `mediamtx.exe` (`infra/mediamtx.yml`, `record: no`), plus optional Tauri v2 desktop wrapper (ADR-001) and Vite dev servers (`dashboard/`, `responder-pwa/`).
- **Docker Compose (`infra/docker-compose.yml`)**: Runs `postgres` (`postgis/postgis:16-3.4`), `valkey` (`valkey/valkey:8-alpine`), and `osrm` (`osrm/osrm-backend:latest`).

#### 3.2 Privacy-by-Design & Security Controls (`docs/privacy.md`)
- **Zero-Second (0s) Frame Persistence (ADR-006)**: Raw frames from USB, RTSP, or LAN HTTPS phone ingest (`640px` max width @ `2 Hz` JPEG, ADR-005) reside strictly in RAM and are overwritten/released immediately after inference. Only anonymized aggregate telemetry leaves `/edge`.
- **Zero Biometrics**: No face detection/recognition, gait analysis, or cross-camera Re-ID.
- **Responder GPS Consent & TTL**: Responder coordinates require explicit shift opt-in and are stored in Valkey with freshness enforcement (`AEGIS_GPS_STALE_THRESHOLD_SECONDS=120`).
- **Indian DPDP Act 2023 Engineering Alignment**: Data minimization, purpose limitation, and storage limitation (see legal disclaimer in `docs/privacy.md`—engineering alignment, not formal legal certification).
- **API & Auth Hardening**: HS256 JWT authentication with 5 RBAC roles (`admin`, `supervisor`, `security`, `medical`, `volunteer`), `SecurityHeadersMiddleware` (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on `/api/v1/*`), and `SlidingWindowRateLimiter` on `POST /api/v1/auth/login`.

---

### Chapter 4: Methodology

#### 4.1 Hybrid Kalman Occupancy Estimation (`edge/fusion/hybrid_estimator.py`)
Tripwire flow counters (`obs_in - obs_out`) exhibit low short-term variance but suffer unbounded cumulative drift under asymmetric miss rates. Periodic density snapshots (`DM-Count`) are unbiased in expectation but noisier frame-to-frame. `HybridOccupancyEstimator` implements a 1D Kalman filter fusing signed tripwire net flow (`process_noise_q=0.5`) with periodic density snapshots (`measurement_noise_r=4.0`), outputting point estimates clamped to `>= 0` alongside 95% confidence bounds (`uncertainty_low`, `uncertainty_high`) and `correction_source` (`tripwire_flow` or `density_snapshot`).

#### 4.2 Regime-Adaptive Switching (`edge/fusion/regime_switcher.py`)
`RegimeAdaptiveController` prevents oscillation between `SPARSE` (`YOLOX-Nano` + `ByteTrack`) and `DENSE` (`DM-Count`) inference modes using dual-threshold hysteresis:
- **Upward transition (`SPARSE -> DENSE`)**: Triggered when crowd density exceeds `theta_high = 0.72` persons/m² for `window_up = 3` consecutive frames, or when inference latency exceeds `frame_budget_ms = 100.0`.
- **Downward transition (`DENSE -> SPARSE`)**: Triggered when density remains below `theta_low = 0.43` persons/m² for `window_down = 5` consecutive frames.

#### 4.3 Ground-Plane Homography & Physics Congestion (`edge/fusion/homography.py`, `edge/fusion/danger_zones.py`)
- **Homography Projection**: `HomographyCalibrator.project_point` maps image-space foot points to metric ground-plane coordinates `(x_m, y_m)`.
- **Danger & Water-Edge Zones**: `DangerZoneConfig` defines `restricted`, `danger`, and `water_edge` polygons in ground-plane meters with `dwell_seconds=2.0`, `cooldown_seconds=30.0`, and `water_density_threshold=0.72`.
- **Deterministic Physics Congestion**: Congestion early warnings use deterministic physics indicators (density, flow speed/stagnation) with zero learned anomaly detection.

#### 4.4 Congestion-Aware Responder Dispatch (`backend/dispatch/osrm_router.py`)
Candidates are filtered by GPS freshness and role eligibility, routed via OSRM `/table/v1/foot` (with Haversine fallback at walking speed), and ranked by a composite score combining normalized congestion-adjusted ETA (`eta_adjusted_sec`) and `skill_mismatch`. Incident deduplication and escalation thresholds prevent alert storms (`backend/incidents/dedup_and_escalation.py`).

---

### Chapter 5: Implementation

| Subsystem | Key Modules | Technology Stack |
| :--- | :--- | :--- |
| **Edge Inference & Ingest** | `edge/camera_adapters/*`, `edge/detection/yolox_onnx.py`, `edge/density/dm_count_onnx.py`, `edge/tracking/bytetrack.py`, `edge/fusion/*`, `edge/telemetry/pipeline.py` | Python 3.11+, ONNX Runtime, OpenCV/MediaMTX |
| **Backend API & Dispatch** | `backend/main.py`, `backend/auth.py`, `backend/config.py`, `backend/middleware.py`, `backend/dispatch/osrm_router.py`, `backend/incidents/dedup_and_escalation.py`, `backend/notifications/dispatcher.py`, `backend/ws.py` | FastAPI, Pydantic v2, Uvicorn, PostgreSQL+PostGIS, Valkey 8, OSRM |
| **Operator Dashboard** | `dashboard/src/App.tsx`, `dashboard/src/components/*`, `dashboard/src/api/*` | React 18, TypeScript, Vite, Leaflet, Recharts, Lucide |
| **Responder PWA** | `responder-pwa/src/App.tsx`, `responder-pwa/public/sw.js`, `responder-pwa/src/offline/*` | React 18, TypeScript, Vite, Service Worker, Web Push |
| **Evaluation & Simulation** | `eval/phase4_ablation.py`, `eval/phase6_multicam_bench.py`, `sim/dispatch_benchmark.py` | Python 3.11+, `psutil`, `numpy` |

---

### Chapter 6: Experimental Evaluation & Ablations

> **Strict Grounding in `docs/EVAL_RESULTS.md`**:
> - **Recorded Hardware Benchmark Status**: **NO BENCHMARKS HAVE BEEN RUN YET.** (`docs/EVAL_RESULTS.md`, Benchmark Run Log: `*None yet*`).
> - **Target Metrics (`docs/metrics.md`)**: `>= 8 FPS` CPU edge throughput, `<= 5.0 s` end-to-end alert p95 latency, `<= 250 ms` OSRM p95 route query, and `0 s` frame persistence are **UNVERIFIED engineering targets** (except `0 s` persistence, which is an architectural invariant).

#### 6.1 Reproducible Evaluation Harnesses (Implemented, `SIMULATED` / `NOT VERIFIED`)
1. **Ablation 1 & 2 (`python -m eval.phase4_ablation`)** — `SIMULATED`:
   - *Ablation 1 (Occupancy Drift)*: Compares `tracking_only`, `density_only`, and `hybrid_kalman` across `short` (60 steps), `medium` (300 steps), and `long` (900 steps) synthetic pedestrian streams (`is_simulated=True`).
   - *Ablation 2 (Regime Switching)*: Compares fixed `DENSE` compute units (`4.0` units/frame) against `RegimeAdaptiveController` (`1.0` unit `SPARSE`, `4.0` units `DENSE`) across a synthetic Sparse → Dense → Sparse wave.
   - *Field Status*: Real bathing-ghat field accuracy is **NOT VERIFIED**.
2. **Multi-Camera CPU Scalability (`python -m eval.phase6_multicam_bench`)** — `SIMULATED` camera streams + `MEASURED` local ONNX Runtime CPU execution:
   - Benchmarks 1, 4, and 9 round-robin `SimulatedCameraAdapter` streams running real `YOLOXNanoDetector` (`models/yolox_nano.onnx`) + `ByteTracker`, reporting `aggregate_fps`, `per_stream_fps`, `inference_p50_ms`, `inference_p95_ms`, `cpu_percent`, and `rss_mb`.
   - *Status*: Results depend on host hardware and must be logged in `docs/EVAL_RESULTS.md` before citing specific FPS or latency numbers.
3. **Dispatch Policy Comparison (`python -m sim.dispatch_benchmark`)** — `SIMULATED`:
   - Compares `nearest_by_distance` vs `congestion_aware` dispatch across synthetic congested bathing-ghat scenarios (`route_source="simulated_osrm_model"`, `is_simulated=True`).
   - *Field Status*: Live OSRM routing and field dispatch performance are **NOT VERIFIED**.

---

### Chapter 7: Conclusion & Future Work

Aegis Crowd Safety demonstrates an end-to-end, permissively licensed, privacy-by-design crowd safety architecture combining native Windows edge inference, 1D Kalman occupancy fusion, hysteresis regime switching, ground-plane physics congestion detection, and congestion-aware pedestrian dispatch.

**Future Work**:
1. Execute and record hardware benchmark runs (`eval.phase6_multicam_bench`, live OSRM latency, end-to-end alert latency) in `docs/EVAL_RESULTS.md`.
2. Conduct field calibration and non-commercial research validation (`ShanghaiTech` / `UCF-QNRF` under `eval/LICENSE_REGISTRY.md` terms) to establish verified MAE/RMSE baselines.
3. Complete Tauri v2 desktop shell packaging and multi-node edge failover testing.

---

## Part II: Research Paper Skeleton (IEEE Conference Format)

### Title
**Aegis Crowd Safety: Privacy-Preserving Regime-Adaptive Crowd Estimation and Congestion-Aware Responder Dispatch**

### Authors
*Author 1, Author 2, Author 3, Guide/Advisor — Department of Computer Science & Engineering*

### Abstract
Crowd crushes and water-edge bottlenecks at high-density public gatherings require low-latency situational awareness without sacrificing individual privacy. We present **Aegis Crowd Safety**, an edge-to-dispatch architecture enforcing zero-second (0s) raw frame persistence and zero biometric processing. On the edge, a hysteresis `RegimeAdaptiveController` switches between `SPARSE` (`YOLOX-Nano` + `ByteTrack`) and `DENSE` (`DM-Count`) inference, while a 1D Kalman `HybridOccupancyEstimator` fuses signed tripwire flow with periodic density snapshots. Ground-plane homography projects foot points into metric space for deterministic physics congestion and water-edge danger-zone alerting. On the backend, congestion-aware dispatch ranks responders using pedestrian `OSRM` (`foot.lua`) routing and crowd-penalty scoring. All evaluation harnesses currently operate on deterministic synthetic streams (`SIMULATED`), and per `docs/EVAL_RESULTS.md`, hardware benchmark logs remain **NOT VERIFIED** pending target-host execution.

### I. Introduction
- Motivation: Crowd safety at riverfront bathing ghats and mass gatherings; failure modes of static CCTV and AGPL/source-available dependencies.
- Contributions: (1) Strict RAM-only, non-biometric edge architecture; (2) Hysteresis regime-adaptive switching + 1D Kalman occupancy fusion; (3) Ground-plane physics danger-zone detection; (4) Congestion-aware OSRM pedestrian dispatch; (5) Reproducible simulation/ablation suite with explicit verification boundaries.

### II. Related Work
- Object detection vs. density-map crowd counting (`YOLOX`, `DM-Count`).
- Multi-object tracking (`ByteTrack`) and ephemeral flow estimation.
- Pedestrian emergency routing (`OSRM` `foot.lua`) and privacy-preserving video analytics.

### III. Proposed Methodology
1. **Hybrid Kalman Occupancy Estimation**: State-space formulation fusing tripwire net flow (`Q = 0.5`) and periodic density snapshots (`R = 4.0`) with 95% confidence intervals.
2. **Regime-Adaptive Switching**: Dual-threshold hysteresis (`theta_high = 0.72`, `theta_low = 0.43`, `window_up = 3`, `window_down = 5`, `frame_budget_ms = 100.0`).
3. **Physics Congestion & Danger-Zone Detection**: Homography projection to `(x_m, y_m)`, polygon dwell/cooldown state machine, and deterministic physics congestion indicators.
4. **Congestion-Aware Dispatch**: OSRM pedestrian ETA + corridor congestion penalty + skill mismatch scoring with Haversine fallback.

### IV. Experimental Setup & Results
- **Ground-Truth Benchmark Status (`docs/EVAL_RESULTS.md`)**: `Status: NO BENCHMARKS HAVE BEEN RUN YET.` All target figures in `docs/metrics.md` (`>= 8 FPS`, `<= 5.0 s` p95 alert latency, `<= 250 ms` OSRM p95) are **UNVERIFIED engineering targets**.
- **Simulated Ablation Harnesses (`SIMULATED`, `is_simulated=True`)**:
  - `eval.phase4_ablation`: Occupancy drift (`tracking_only` vs `density_only` vs `hybrid_kalman` at 60/300/900 steps) and regime-switching compute savings.
  - `eval.phase6_multicam_bench`: 1/4/9 simulated camera streams with real `YOLOX-Nano` ONNX Runtime CPU inference (`MEASURED` on host when executed, not yet logged in `docs/EVAL_RESULTS.md`).
  - `sim.dispatch_benchmark`: `nearest_by_distance` vs `congestion_aware` ETA and escalation hit rate (`route_source="simulated_osrm_model"`).
- **Explicit Disclaimer**: Real bathing-ghat field accuracy, live OSRM routing latency, and end-to-end field performance are **NOT VERIFIED**.

### V. Limitations & Future Work
- Absence of logged hardware benchmark runs in `docs/EVAL_RESULTS.md`.
- Synthetic-only validation (`is_simulated=True`); field calibration and non-commercial dataset benchmarking (`ShanghaiTech`, `UCF-QNRF`) remain future work.
- Single-host edge scaling limits without discrete GPU/OpenVINO tuning.

### References
*(To be populated with citations for YOLOX, DM-Count, ByteTrack, OSRM, Kalman filtering, and Indian DPDP Act 2023.)*

---

## Part III: 10-Slide Capstone Presentation Outline

| Slide | Title | Key Content & Talking Points | Visual / Demo | Evidence Status |
| :---: | :--- | :--- | :--- | :--- |
| **1** | Title & Problem Statement | Aegis Crowd Safety; why mass gatherings (bathing ghats, festivals) need crush prevention without surveillance | Title graphic + ghat bottleneck diagram | Context |
| **2** | Objectives & Privacy Mandate | 0s RAM-only frame persistence, zero biometrics/Re-ID, permissive OSS licensing, DPDP Act 2023 alignment | Privacy boundary diagram (`docs/privacy.md`) | Architectural Invariant |
| **3** | Licensing & Stack Decisions | Why YOLOX-Nano (`Apache-2.0`), DM-Count (`MIT`), ByteTrack (`MIT`), Valkey (`BSD-3-Clause`), OSRM (`BSD-2-Clause`) over AGPL/RSALv2 | License comparison table (`eval/LICENSE_REGISTRY.md`) | Verified |
| **4** | System Architecture | Native Windows `/edge` + `mediamtx.exe` (ADR-002) + Docker PostGIS/Valkey/OSRM + React Dashboard & Responder PWA | Architecture block diagram | Implemented |
| **5** | Hybrid Kalman Occupancy | Fusing drift-prone tripwire flow with noisy density snapshots via 1D Kalman filter + 95% CI | `eval.phase4_ablation` Ablation 1 plot | `SIMULATED` |
| **6** | Regime-Adaptive Switching | Hysteresis controller (`theta_high=0.72`, `theta_low=0.43`) switching `SPARSE <-> DENSE` to save CPU | `SPARSE -> DENSE -> SPARSE` state diagram | `SIMULATED` |
| **7** | Ground-Plane Physics & Danger Zones | Homography `(x_m, y_m)`, water-edge density threshold (`0.72`), dwell/cooldown, deterministic physics congestion | Calibrated polygon overlay mockup | Implemented / `NOT VERIFIED` in field |
| **8** | Congestion-Aware Dispatch | OSRM `foot.lua` + Haversine fallback, congestion penalty scoring, incident dedup, Web Push + Telegram | `sim.dispatch_benchmark` comparison | `SIMULATED` / Live OSRM `NOT VERIFIED` |
| **9** | Live Demo / System Walkthrough | Backend (`uvicorn`), Dashboard (`5173`), Responder PWA (`5174`), `pytest` suite | Live local run or recorded walkthrough | Local Functional |
| **10** | Evaluation Status & Future Work | Honest status from `docs/EVAL_RESULTS.md` (`NO BENCHMARKS HAVE BEEN RUN YET`); roadmap for field validation | `EVAL_RESULTS.md` status table | `UNVERIFIED` targets |
