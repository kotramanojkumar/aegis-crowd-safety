# Aegis Crowd Safety — Novelty & Research Contribution Defence

This document prepares you to defend **what is genuinely contributed** in Aegis Crowd Safety without overclaiming novelty, publication status, or unverified field performance.

---

## 1. Contribution Taxonomy (Honest Academic Framing)

| Category | Definition | Where Aegis Qualifies |
| :--- | :--- | :--- |
| **Engineering Contribution** | Building reliable, privacy-by-design, permissive-license software modules | RAM-only `FramePacket` / `BoundedFrameQueue`, `CPUAwareScheduler`, `HomographyCalibrator` `is_calibrated` guard, `IncidentDeduplicator`, `EscalationEngine`, 5-role RBAC & security hardening |
| **System Integration Contribution** | Connecting edge CV, spatial geometry, real-time WebSockets, routing, and PWA workflows end-to-end | Native Windows `/edge` + FastAPI + React Dashboard + Responder PWA + Docker infra blueprint |
| **Experimental Contribution** | Measuring real hardware CPU inference & WebSocket latency + running reproducible `is_simulated=True` ablations | Physical USB `28.69 FPS` (`11.61 ms p50`), `14.606 ms p50` WS latency, `eval/phase4_ablation.py`, `sim/dispatch_benchmark.py`, `eval/phase6_multicam_bench.py` |
| **Potential Research Novelty** *(Requires Formal Literature Comparison)* | Algorithmic combinations tailored to safety-critical ghat scenarios | Jointly coupling hysteresis regime switching + 1D Kalman flow/density fusion + deterministic physics congestion + density-adjusted pedestrian dispatch. **Must NOT be claimed as proven SOTA without real-dataset comparison.** |

---

## 2. Detailed Analysis of the 6 Implemented Mechanisms

### Mechanism 1: Hybrid Occupancy Estimation (Signed Tripwire Flow + Density Snapshot Correction)
- **Problem Addressed**: Pure tracking-by-detection drifts over time under occlusions (`RMSE = 54.34` in simulation), while pure density estimation exhibits frame-to-frame noise (`RMSE = 10.67`) and lacks directional flow.
- **How It Works**: `TripwireCounter` (`edge/tracking/bytetrack.py`) computes signed `(in_delta - out_delta)` using 2D cross-product foot-point crossings with per-track deduplication; periodic density snapshots anchor the cumulative count.
- **Why Useful**: Combines smooth frame-to-frame flow tracking with drift-resetting density corrections.
- **Implementation**: `TripwireCounter` + `HybridOccupancyEstimator` (`edge/fusion/hybrid_estimator.py`).
- **Evaluation & Evidence**: Verified in unit tests (`tests/unit/test_phase2_detection_tracking.py`, `tests/unit/test_phase4_hybrid_and_homography.py`) and 900-step **SIMULATED** ablation (`eval/phase4_ablation.py`: Hybrid RMSE `2.0245` vs. `54.3362` tracking-only and `10.6722` density-only).
- **What Remains Unverified**: Live `DMCountONNXEstimator` checkpoint inference and real-world bathing-ghat accuracy.
- **Contribution Type**: **System Integration + Experimental (Simulated)**; potential research contribution only after real-dataset benchmarking.

### Mechanism 2: Kalman-Based Fusion with Uncertainty Intervals
- **Problem Addressed**: Point-estimate crowd counts give operators no indication of estimation confidence when tracking drifts or snapshots are delayed.
- **How It Works**: 1D Kalman filter (`Q = 0.5`, `R = 4.0`) propagates state variance `P` during flow prediction (`P = P + Q`), shrinks `P` on density update (`P = (1 - K)P`), clamps estimates to `>= 0.0`, and outputs 95% CI `[max(0, x̂ - 1.96√P), x̂ + 1.96√P]`.
- **Why Useful**: Quantifies estimation uncertainty directly in `TelemetryCountEvent` (`uncertainty_low`, `uncertainty_high`).
- **Implementation**: `HybridOccupancyEstimator` (`edge/fusion/hybrid_estimator.py`).
- **Evaluation & Evidence**: Edge-case unit tests (zero flow, sudden jumps, missing snapshots, noisy updates) + 900-step **SIMULATED** ablation (`96.11%` empirical 95% CI coverage).
- **What Remains Unverified**: Calibration of `Q`/`R` against real crowd ground-truth counts.
- **Contribution Type**: **Engineering + Experimental (Simulated)**.

### Mechanism 3: CPU-Aware Regime Switching Between Sparse Tracking & Dense Estimation
- **Problem Addressed**: Running both object tracking and dense density estimation continuously wastes CPU, while switching on a single threshold causes mode flapping.
- **How It Works**: `RegimeAdaptiveController` (`edge/fusion/regime_switcher.py`) uses hysteresis (`θ_high = 0.72 p/m²` over `window_up = 3`; `θ_low = 0.43 p/m²` over `window_down = 5`) plus a `frame_budget_ms = 100.0` latency override.
- **Why Useful**: Bounds CPU load on commodity Windows hosts without discrete GPUs.
- **Implementation**: `RegimeAdaptiveController` + `CPUAwareScheduler` (`edge/telemetry/pipeline.py`).
- **Evaluation & Evidence**: Unit-tested state transitions + `49.5%` **SIMULATED** compute-unit savings (`eval/phase4_ablation.py`); real USB pipeline `CPUAwareScheduler` skipped `3/60` frames with `0` queue drops.
- **What Remains Unverified**: Real-world CPU savings when switching to an actual live DM-Count ONNX model.
- **Contribution Type**: **Engineering + System Integration**.

### Mechanism 4: Physics-Indicator-Based Congestion Warning
- **Problem Addressed**: Black-box learned anomaly detectors lack labeled stampede training data and produce opaque alerts operators cannot audit.
- **How It Works**: `PhysicsCongestionDetector` (`edge/fusion/danger_zones.py`) computes three deterministic metrics on calibrated tracks: `crowd_pressure = ρ × Var(speed)` (`≥ 0.5`), `flow_conflict_ratio` (`v_i · v_j < 0` pairs / total pairs, `≥ 0.25`), and `density_trend = Δρ/Δt` (`≥ 0.2`).
- **Why Useful**: Every `CongestionEarlyWarning` lists exact `triggered_reasons` and physical measurements.
- **Implementation**: `PhysicsCongestionDetector` (`edge/fusion/danger_zones.py`).
- **Evaluation & Evidence**: Verified via deterministic unit/integration tests (`tests/unit/test_phase5_danger_zones.py`).
- **What Remains Unverified**: Threshold tuning and false-alarm rate on real bathing-ghat crowd turbulence.
- **Contribution Type**: **Engineering Contribution** (interpretable domain-physics instrumentation).

### Mechanism 5: Ground-Plane Danger-Zone Monitoring (with Water-Edge Fallback)
- **Problem Addressed**: Image-space bounding boxes cannot tell whether someone is near a water edge, and partially submerged people lose visible foot-points.
- **How It Works**: Projects foot-points through `HomographyCalibrator`, runs `point_in_polygon()` on calibrated `(x_m, y_m)` polygons (`restricted`, `danger`, `water_edge`) with `2.0 s` dwell debounce and `30.0 s` cooldown, plus a `water_edge_density` fallback (`≥ 0.72 p/m²`).
- **Why Useful**: Prevents transient boundary-touch false alarms and protects occluded water-edge crowds.
- **Implementation**: `DangerZoneMonitor` (`edge/fusion/danger_zones.py`) + `HomographyCalibrator` (`edge/fusion/homography.py`).
- **Evaluation & Evidence**: Unit-tested dwell, cooldown, boundary points, and uncalibrated rejection (`tests/unit/test_phase5_danger_zones.py`).
- **What Remains Unverified**: Field accuracy on oblique water-edge camera angles.
- **Contribution Type**: **Engineering + System Integration**.

### Mechanism 6: Congestion-Aware Emergency Responder Dispatch
- **Problem Addressed**: Straight-line nearest-responder dispatch ignores pedestrian slowdown in dense crowds and lacks skill/workload/staleness balancing.
- **How It Works**: `CongestionAwareDispatcher` (`backend/dispatch/osrm_router.py`) scales pedestrian ETA by zone density (`eta_adj = eta_base * (1 + 0.3 * density_p_m2)`) and scores candidates on ETA (`0.5`), skill match (`0.2`), workload (`0.2`), and GPS staleness (`0.1`), with automatic Haversine (`1.3 m/s`) fallback if OSRM is unreachable.
- **Why Useful**: Routes responders around/accounting for crowd bottlenecks while respecting GPS consent and staleness.
- **Implementation**: `CongestionAwareDispatcher`, `OSRMClient`, `HaversineRouteEstimator`.
- **Evaluation & Evidence**: Unit/integration tests + `sim/dispatch_benchmark.py` (`SIMULATED`, 120 emergencies, `seed=42`: `-20.97%` mean ETA reduction, `174.80 s -> 138.14 s`).
- **What Remains Unverified**: Live `osrm-backend` (`foot.lua`) container routing.
- **Contribution Type**: **System Integration + Experimental (Simulated)**.

---

## 3. Difficult Panel Questions & Model Answers

### Q1. *"What exactly is novel here? Aren't YOLOX, ByteTrack, Kalman filters, and OSRM all existing tools?"*
> **Answer**: "Yes—YOLOX, ByteTrack, Kalman filtering, and OSRM are established building blocks, and we do not claim to have invented them. Our contribution is **engineering and system-integration novelty**: unifying them into a strict **0-second RAM-only, non-biometric, permissive-license** pipeline tailored for Indian bathing ghats, with an `is_calibrated`-enforced metric geometry layer, deterministic physics congestion indicators, and density-adjusted responder dispatch. Proving algorithmic SOTA over prior papers requires real-dataset field benchmarking, which we transparently list as future work."

### Q2. *"Why is this better than existing crowd monitoring?"*
> **Answer**: "Existing CCTV walls require manual watching and store identifiable video on disk. Commercial/academic YOLO pipelines often use AGPL-3.0 licenses or lack metric homography and congestion-aware dispatch. Aegis gives supervisors physical density (`p/m²`), 95% confidence bounds, explainable physics warnings, and congestion-aware dispatch while keeping raw video strictly in RAM."

### Q3. *"Why should your method be published? (Or: Is this publishable as-is?)"*
> **Answer**: "As-is, this is a **completed B.Tech engineering prototype**, not a published research paper—and we explicitly do not claim publication or proven SOTA. To become publishable at a venue, we would first need to benchmark the live DM-Count checkpoint and evaluate the full pipeline on real annotated crowd/ghat video against existing baselines."

### Q4. *"What is the scientific/technical contribution?"*
> **Answer**: "Technically, we formulate zone occupancy estimation as a regime-switched 1D Kalman state-space problem coupling signed tripwire flow with density snapshots, enforce planar homography validity before metric density/danger-zone decisions, and couple real-time zone density into multi-factor pedestrian responder scoring."

### Q5. *"What is the strongest experimental evidence in your project?"*
> **Answer**: "Our strongest **measured** evidence is end-to-end real-time CPU execution on commodity Windows hardware: **28.69 FPS** on a physical USB webcam with **11.61 ms (p50)** YOLOX-Nano inference, **14.606 ms (p50)** WebSocket telemetry latency, **0 disk frame writes** under 45-request burst ingest, and **83/83 passing automated tests**."

### Q6. *"What are the main weaknesses of your proposed method?"*
> **Answer**: "Four honest weaknesses: (1) live DM-Count `.onnx` weights and real-world crowd MAE/RMSE are `NOT VERIFIED`; (2) live PostgreSQL, OSRM, MediaMTX/RTSP, phone LAN HTTPS, and Web Push/Telegram remain `NOT VERIFIED`; (3) homography assumes a locally planar ground surface; and (4) three Medium security findings (`SEC-007`, `SEC-008`, `SEC-009`) and single-process in-memory state remain open."
