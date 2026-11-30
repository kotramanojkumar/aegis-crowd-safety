# Aegis Crowd Safety — Detailed Speaker Notes (Slides 1–22)

Use these speaker notes alongside `presentation/AEGIS_FINAL_PRESENTATION.pptx` during the VIT Vellore B.Tech CSE Capstone Final Review. Total target presentation time: **12–15 minutes** (~35–45 seconds per slide).

---

### Slide 1 — Title Slide
> "Good morning/afternoon to the panel. Our B.Tech CSE capstone project is **Aegis Crowd Safety** — a real-time, privacy-preserving crowd monitoring, risk detection, and emergency responder dispatch prototype. The codebase is at Phase 7 baseline (`8b426c0`), and today we will walk through what we built, how the algorithms work, what we measured on real hardware versus synthetic simulation, and what remains unverified."

### Slide 2 — Abstract
> "Aegis is a three-tier prototype: a native Windows edge vision tier, a FastAPI control-plane backend, and two React frontends—an Operator Dashboard and a Responder PWA. A key design constraint is privacy: raw frames stay strictly in RAM with **0-second disk persistence**, zero face recognition, and zero biometrics. On hardware, we measured **28.69 FPS** on a USB webcam with **11.61 ms** p50 YOLOX-Nano CPU inference, **14.606 ms** WebSocket telemetry latency, and **83 passing tests**."

### Slide 3 — Problem Statement
> "Traditional crowd surveillance has three core failures: first, operators watching raw CCTV feeds cannot see physical density in persons per square metre; second, storing raw video or running facial recognition creates serious privacy and DPDP Act 2023 risks; and third, straight-line nearest-responder dispatch ignores crowd congestion that slows foot responders down."

### Slide 4 — Motivation & Real-World Importance
> "Our motivating scenario is Indian bathing ghats during mass gatherings like Kumbh Mela or Makar Sankranti, where thousands of pilgrims move through narrow stepped embankments and water edges. When density reaches Fruin LOS F (≥ 2.17 p/m²), crowd turbulence can escalate rapidly. Our goal is to provide quantitative early warnings without building a biometric surveillance system."

### Slide 5 — Existing Systems & Their Limitations
> "This table compares existing approaches with Aegis. Unlike cloud NVR analytics, Aegis never writes video to disk. Unlike Ultralytics YOLO (which uses AGPL-3.0), Aegis uses permissive licenses—YOLOX-Nano under Apache-2.0 and ByteTrack under MIT. And unlike distance-only dispatch, Aegis models density-adjusted pedestrian travel time."

### Slide 6 — Proposed Aegis Crowd Safety System
> "Aegis is structured around three pillars: Privacy-by-Design at the ingest layer (`record: no`, RAM-only `FramePacket`), Hybrid Edge Intelligence (combining detection, tracking, Kalman fusion, and calibrated physics), and Operational Command & Dispatch (5-role RBAC, Incident FSM, and OSRM/Haversine routing)."

### Slide 7 — Project Objectives
> "We defined six engineering objectives and mapped every one to concrete modules in the repository. Importantly, we also separated what is verified (such as YOLOX CPU inference, Kalman math, and 83 automated tests) from integrations that remain unverified against live external services."

### Slide 8 — System Architecture
> "Here is the complete three-tier architecture. Notice why the Edge Tier runs natively on Windows: Docker Desktop on Windows uses WSL2, which does not natively expose USB UVC webcams without `usbipd-win`. Running `/edge` natively on Windows gives direct `cv2.CAP_DSHOW` access while keeping PostgreSQL/PostGIS, Valkey, and OSRM in Docker. Only anonymized `TelemetryCountEvent` JSON leaves the edge."

### Slide 9 — Camera Integration Architecture
> "All four camera adapters implement a unified `CameraAdapter` protocol in `edge/camera_adapters/base.py`. `CameraStreamMonitor` uses a `BoundedFrameQueue` of size 4 that drops the oldest frame on overflow so inference never stalls on stale frames. `USBCameraAdapter` was tested on hardware; RTSP/MediaMTX and physical phone LAN HTTPS pairing are implemented in code but remain `NOT VERIFIED` end-to-end."

### Slide 10 — YOLOX-Nano Person Detection
> "We use `models/yolox_nano.onnx` (3.66 MB, Apache-2.0, locally SHA-256 verified). Frames are letterbox-resized to 416×416 in RAM, run through ONNX Runtime `CPUExecutionProvider`, decoded across strides 8, 16, and 32, filtered to `class_id == 0` (person), and cleaned with greedy IoU NMS (0.45). On CPU, inference takes 11.61 ms at p50."

### Slide 11 — ByteTrack Multi-Object Tracking
> "Instead of appearance or facial embeddings, ByteTrack uses pure two-stage IoU association via the Hungarian algorithm: first matching high-confidence detections (≥ 0.5), then recovering occluded pedestrians from low-confidence detections (≥ 0.1). Velocity is smoothed with EMA (α = 0.65) and decayed by 0.9. Track IDs are ephemeral RAM integers only."

### Slide 12 — Tripwire Entry/Exit Counting
> "For each tracked person, we take the bottom-center foot-point `((x1+x2)/2, y2)` and test whether the segment from previous to current position intersects the virtual tripwire `(p1, p2)`. A 2D cross-product determines entry versus exit direction, and a `_counted_track_ids` set ensures each track ID is counted at most once."

### Slide 13 — Hybrid Occupancy Estimation & Regime Switching
> "Tracking alone drifts over time due to missed detections and ID switches; density estimation alone has higher frame-to-frame noise in sparse scenes. `RegimeAdaptiveController` switches between `SPARSE` (YOLOX+ByteTrack) and `DENSE` (DM-Count interface) using hysteresis (`θ_high = 0.72`, `θ_low = 0.43`). Note clearly that the live DM-Count checkpoint is `NOT VERIFIED`."

### Slide 14 — Kalman Filter-Based Fusion
> "Our `HybridOccupancyEstimator` is a 1D Kalman filter. Between density snapshots, tripwire net flow `(in - out)` drives the prediction step with process noise `Q = 0.5`. When a density snapshot `z_t` arrives, the update step corrects the estimate with measurement noise `R = 4.0`, clamps occupancy to ≥ 0, and outputs a 95% confidence interval `± 1.96√P`. In our 900-step **SIMULATED** ablation, hybrid RMSE dropped to **2.0245** vs. 54.34 for tracking-only."

### Slide 15 — Homography Calibration & Crowd Density
> "To convert pixel detections into real-world metres, operators select at least 4 non-collinear ground points in `CalibrationModal`. `HomographyCalibrator` validates non-collinearity, computes the 3×3 homography `H`, projects foot-points to `(x_m, y_m)`, computes zone area via the Shoelace formula, and classifies density using Fruin Level of Service A–F. Uncalibrated cameras are blocked from reporting `p/m²`."

### Slide 16 — Danger-Zone Detection & Congestion Indicators
> "`DangerZoneMonitor` checks calibrated foot-points against `restricted`, `danger`, and `water_edge` polygons with a 2-second dwell-time debounce and 30-second cooldown, plus a water-edge density fallback (`0.72 p/m²`) for partially submerged people. `PhysicsCongestionDetector` computes deterministic physics indicators—crowd pressure (`ρ × speed_variance`), flow conflict ratio, and density trend—avoiding opaque black-box anomaly claims."

### Slide 17 — Incident Management & Emergency Dispatch
> "Incidents follow a strict 5-state FSM (`Created -> Notified -> Acknowledged -> Assigned -> Resolved`). `IncidentDeduplicator` merges duplicates within 50 m and 300 s, and `EscalationEngine` escalates unacknowledged alerts at 60 s, 180 s, and 300 s. `CongestionAwareDispatcher` uses OSRM `foot.lua` (with Haversine 1.3 m/s fallback) and scales ETA by zone density."

### Slide 18 — Operator Dashboard & Responder PWA
> "This is an actual screenshot from our browser verification showing the Leaflet `VenueMap` with 4 zone polygons, 3 camera markers, and the `CameraWall` with `SIMULATED` badges. Alongside the React Dashboard, the Responder PWA provides an explicit GPS consent toggle and an offline action queue via `sw.js`."

### Slide 19 — Security & Privacy Architecture
> "In Phase 6, we fixed 8 security findings (`SEC-001`–`SEC-006`, `SEC-010`, `SEC-011`), including WebSocket JWT auth (`1008`), responder IDOR protection, SSRF removal, production secret guards, security headers, and login rate limiting. Transparently, 3 Medium findings remain **OPEN**: PWA `localStorage` JWT (`SEC-007`), phone pairing LAN HTTPS/pruning (`SEC-008`), and full-body read before `MAX_FRAME_BYTES` (`SEC-009`)."

### Slide 20 — Experimental Evaluation & Results
> "We strictly separate measured results from simulated results. Measured: **83/83 `pytest` tests passed**, **28.69 FPS** on physical USB webcam, **14.606 ms p50** WebSocket latency, and 0 disk writes in 9-stream burst ingest. Simulated: **98.36 agg FPS** at 9 simulated streams (with real YOLOX CPU inference) and **-20.97% ETA reduction** in 120 simulated emergencies."

### Slide 21 — Limitations & Future Scope
> "To maintain full academic honesty, we document all 12 `NOT VERIFIED` integrations—including live PostgreSQL/PostGIS, live OSRM, live MediaMTX/RTSP, physical phone LAN HTTPS, live DM-Count weights, live Web Push/Telegram, and `ruff`/`mypy`. Future work focuses on hardware field trials, Valkey-backed distributed rate limiting, and resolving `SEC-007`–`SEC-009`."

### Slide 22 — Conclusion & References
> "In conclusion, Aegis Crowd Safety delivers a verified, privacy-preserving capstone baseline that bridges edge computer vision, calibrated crowd physics, and congestion-aware dispatch. Thank you, and I welcome your questions."
