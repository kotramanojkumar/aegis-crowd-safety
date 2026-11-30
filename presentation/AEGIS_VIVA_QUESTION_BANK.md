# Aegis Crowd Safety — Technical Viva Question Bank

Every question below is structured for confident defence before a VIT Vellore B.Tech CSE panel:
1. **Simple Explanation** — intuitive 1–2 sentence takeaway.
2. **Technically Correct Explanation** — precise algorithmic/architectural details.
3. **Example from Aegis** — exact file, class, parameter, or measured value in our repository.
4. **Possible Follow-Up Question** — likely next question from the examiner with a brief pointer.

---

## Category A — Project Fundamentals

### A1. Why did you choose this project?
1. **Simple**: Large Indian festivals and bathing ghats face preventable crowd crushes, while conventional CCTV either overloads human operators or violates privacy by recording everyone.
2. **Technical**: Mass gatherings exhibit nonlinear density-flow transitions (Fruin LOS A→F) requiring real-time metric density (`persons/m²`), automated bottleneck physics, and privacy-preserving RAM-only edge processing aligned with data minimization.
3. **Aegis Example**: Designed for stepped bathing ghats (e.g., Kumbh Mela scenarios seeded in `dashboard`) with `0s` raw frame persistence (`docs/privacy.md`) and `DangerZoneMonitor` water-edge protection.
4. **Follow-Up**: *How is your ghat scenario different from a stadium?* — Bathing ghats have oblique pole angles, water-edge drowning hazards, and partial submersion occlusion, handled via `water_edge` density fallback (`edge/fusion/danger_zones.py`).

### A2. What problem does it solve?
1. **Simple**: It replaces passive CCTV watching with real-time crowd density alerts, danger-zone warnings, and smarter responder dispatch—without saving video or identifying faces.
2. **Technical**: Solves three coupled gaps: (a) uncalibrated pixel counting → 4-point homography metric density; (b) tracking drift vs. density noise → 1D Kalman hybrid fusion; (c) static distance dispatch → density-adjusted pedestrian ETA.
3. **Aegis Example**: `EdgeVisionPipeline` emits `TelemetryCountEvent` JSON (`backend/contracts.py`) containing `person_count`, `density_p_m2`, and `uncertainty_low`/`high` with zero image bytes.
4. **Follow-Up**: *Can it prevent a stampede on its own?* — No; it provides quantitative early warnings (`PhysicsCongestionDetector`) and faster dispatch (`CongestionAwareDispatcher`) to assist human supervisors.

### A3. Who are the intended users?
1. **Simple**: Control-room administrators/supervisors and field responders (security, medical, and volunteers).
2. **Technical**: Five RBAC roles enforced in `backend/contracts.py` (`Role` enum): `admin`, `supervisor`, `security`, `medical`, and `volunteer`, split across the React Operator Dashboard and Responder PWA.
3. **Aegis Example**: `admin`/`supervisor` calibrate cameras and manage zones; `security` handles danger-zone intrusions; `medical`/`volunteer` acknowledge and resolve incidents via `responder-pwa/`.
4. **Follow-Up**: *Can a volunteer change camera calibration?* — No; `require_roles(...)` enforces least privilege on backend routes.

### A4. What makes the system different?
1. **Simple**: Strict RAM-only privacy (0s video storage, no face recognition), permissive open-source licensing, and physics-based crowd warnings rather than black-box AI.
2. **Technical**: Combines Apache-2.0/MIT CV stack (`YOLOX-Nano` + `ByteTrack`), 1D Kalman occupancy fusion with 95% CI, deterministic physics congestion indicators, and congestion-aware OSRM/Haversine dispatch.
3. **Aegis Example**: `eval/LICENSE_REGISTRY.md` explicitly rejects AGPL-3.0 Ultralytics YOLO and RSALv2 Redis in favor of YOLOX-Nano (`Apache-2.0`) and Valkey 8 (`BSD-3-Clause`).
4. **Follow-Up**: *Why not use Ultralytics YOLOv8?* — AGPL-3.0 copyleft requires disclosing network-accessed source modifications; YOLOX-Nano is Apache-2.0.

### A5. What are the project objectives?
1. **Simple**: Build a working, tested, privacy-first prototype from camera input to responder dispatch and honestly report what was measured vs. simulated.
2. **Technical**: Six objectives in `REPORT.md`: (1) RAM-only edge vision, (2) regime-adaptive Kalman occupancy, (3) homography + danger-zone/physics analytics, (4) FastAPI 5-role RBAC + FSM + dispatch, (5) Dashboard + PWA, (6) automated testing, hardware benchmarking, and security audit.
3. **Aegis Example**: Achieved 83 passing `pytest` tests, 28.69 FPS USB webcam throughput, and 8/11 security fixes (`docs/EVALUATION.md`, `docs/SECURITY_FINDINGS.md`).
4. **Follow-Up**: *Which objectives are partially unverified?* — Live external integrations (PostgreSQL, OSRM, RTSP, DM-Count checkpoint, phone LAN HTTPS, Web Push/Telegram).

### A6. What are its limitations?
1. **Simple**: It is a single-node capstone prototype; several external services and real-world bathing-ghat field trials have not been run yet.
2. **Technical**: 12 `NOT VERIFIED` integrations (`docs/EVALUATION.md`), 3 open Medium security findings (`SEC-007`, `SEC-008`, `SEC-009`), in-memory default state (`InMemoryAegisRepository`, `SlidingWindowRateLimiter`, `PairingTokenStore`), and non-commercial dataset domain gap.
3. **Aegis Example**: `eval/phase4_ablation.py` and `sim/dispatch_benchmark.py` use `is_simulated=True`, not live festival footage.
4. **Follow-Up**: *What is needed before production?* — Live DB/OSRM/MediaMTX verification, Valkey-backed rate limiting, and resolving `SEC-007`/`008`/`009`.

---

## Category B — Computer Vision

### B1. What is YOLOX?
1. **Simple**: A fast, modern object detector that finds objects in an image without needing pre-defined anchor boxes.
2. **Technical**: An anchor-free, decoupled-head YOLO variant (`Megvii-BaseDetection/YOLOX`) predicting center offsets, log-scaled width/height, objectness, and class probabilities across multi-scale feature strides (8, 16, 32).
3. **Aegis Example**: Implemented in `edge/detection/yolox_onnx.py` (`YOLOXNanoDetector`) using `models/yolox_nano.onnx` (Apache-2.0).
4. **Follow-Up**: *Why decoupled head?* — Separates classification and regression branches for faster convergence and better localization.

### B2. Why YOLOX-Nano?
1. **Simple**: It is tiny (3.66 MB), fast on a normal laptop CPU, and has a permissive Apache-2.0 license.
2. **Technical**: Designed for edge CPUs (`416×416` input), avoiding GPU dependency while delivering low latency and clean Apache-2.0 licensing (unlike AGPL-3.0 YOLO models).
3. **Aegis Example**: Locally verified SHA-256 `C789161E...7BD18A0B7D`; measured **11.61 ms (p50)** and **14.86 ms (p95)** on CPU (`docs/EVALUATION.md`).
4. **Follow-Up**: *What happens in very dense crowds?* — Bounding-box detectors saturate under heavy occlusion, so `RegimeAdaptiveController` switches to the `DMCountONNXEstimator` interface (`θ_high = 0.72 p/m²`).

### B3. What is ONNX?
1. **Simple**: A standard file format for saving trained AI models so they can run on different frameworks and hardware.
2. **Technical**: Open Neural Network Exchange — an open graph representation for ML operators, decoupling model training (e.g., PyTorch) from deployment inference.
3. **Aegis Example**: `models/yolox_nano.onnx` (3,659,407 bytes) runs without installing PyTorch on the Windows edge node.
4. **Follow-Up**: *What are the input/output tensors?* — Input is NCHW `float32` `(1, 3, 416, 416)`; output is `(1, N, 5+C)` decoded over strides 8, 16, 32.

### B4. Why ONNX Runtime?
1. **Simple**: A lightweight, fast C++/Python engine to run ONNX models on CPU without heavy deep-learning frameworks.
2. **Technical**: `onnxruntime` (MIT license) provides graph optimizations and pluggable Execution Providers (`CPUExecutionProvider` default, optional OpenVINO) with low memory overhead.
3. **Aegis Example**: `ort.InferenceSession(str(resolved), providers=["CPUExecutionProvider"])` in `edge/detection/yolox_onnx.py` used ~128–220 MB RSS in benchmarks.
4. **Follow-Up**: *Did you benchmark OpenVINO?* — No, OpenVINO iGPU/NPU tuning is deferred (`docs/KNOWN_LIMITATIONS.md`).

### B5. What is object detection?
1. **Simple**: Finding *what* objects are in an image and *where* they are by drawing bounding boxes around them.
2. **Technical**: Joint localization (bounding-box regression `x1, y1, x2, y2`) and classification (`person` class 0) with confidence scoring (`obj_conf × cls_score`).
3. **Aegis Example**: `YOLOXNanoDetector.decode_outputs()` filters `best_cls == 0` (`PERSON_CLASS_ID`) with `conf_threshold = 0.25`.
4. **Follow-Up**: *Do you detect vehicles or faces?* — No, only `label="person"` bounding boxes are emitted.

### B6. What is multi-object tracking?
1. **Simple**: Following the same people from frame to frame and giving each person a temporary number so we can measure movement.
2. **Technical**: Data association across consecutive `DetectionBatch` frames to maintain consistent trajectory states `(cx, cy, w, h, vx, vy)` and handle brief occlusions.
3. **Aegis Example**: `ByteTracker` in `edge/tracking/bytetrack.py` emits `TrackingBatch` with ephemeral integer `track_id`s and velocities `(vx, vy)`.
4. **Follow-Up**: *Are track IDs stored in the database?* — Never; they stay in RAM only.

### B7. What is ByteTrack?
1. **Simple**: A fast tracker that uses even low-confidence detections so partially hidden people don't lose their track.
2. **Technical**: Two-stage IoU association using the Hungarian algorithm (`scipy.optimize.linear_sum_assignment`): Stage 1 matches existing tracks to high-confidence detections (`≥ 0.5`); Stage 2 matches remaining tracks to low-confidence detections (`≥ 0.1`).
3. **Aegis Example**: `ByteTracker` (`edge/tracking/bytetrack.py`, MIT) uses `alpha = 0.65`, velocity decay `0.9`, and `max_time_lost = 30` frames.
4. **Follow-Up**: *Why not DeepSORT?* — DeepSORT uses a neural Re-ID appearance model, which increases CPU load and raises biometric Re-ID concerns.

### B8. What is an IoU?
1. **Simple**: Intersection over Union — a score from 0 to 1 measuring how much two boxes overlap.
2. **Technical**: `Area(Box_A ∩ Box_B) / Area(Box_A ∪ Box_B)`. Used both to suppress duplicate boxes (NMS) and to match tracks to detections.
3. **Aegis Example**: `_iou_matrix()` in `edge/tracking/bytetrack.py` and `_nms_boxes()` in `edge/detection/yolox_onnx.py`.
4. **Follow-Up**: *What happens if two boxes don't overlap at all?* — IoU is `0.0`, so `1 - IoU = 1.0` cost, rejected by `min_iou`.

### B9. What is Non-Maximum Suppression?
1. **Simple**: Cleaning up multiple overlapping boxes around the same person by keeping only the most confident one.
2. **Technical**: Greedy algorithm sorting boxes by descending score, selecting the top box, and removing any remaining box whose IoU with it exceeds `nms_threshold`.
3. **Aegis Example**: `_nms_boxes()` in `edge/detection/yolox_onnx.py` with `nms_threshold = 0.45`.
4. **Follow-Up**: *What if two people stand very close?* — If their IoU > 0.45, one box may be suppressed; this is why dense crowds switch to density estimation.

### B10. What is a tripwire?
1. **Simple**: A virtual line drawn across an entrance or exit that counts people walking across it.
2. **Technical**: A 2D line segment `(p1, p2)` tested against each track's foot-point trajectory `(prev, curr)` via segment intersection and 2D cross-product orientation to determine `in` vs. `out`.
3. **Aegis Example**: `TripwireCounter` in `edge/tracking/bytetrack.py` uses `extract_foot_point()` (`((x1+x2)/2, y2)`).
4. **Follow-Up**: *Why use the foot-point instead of box center?* — Feet lie on the ground plane, making homography projection and floor-line crossing geometrically accurate.

### B11. How do you avoid duplicate entry/exit counting?
1. **Simple**: Once a tracked person crosses the line, we remember their temporary track ID so they aren't counted again if they wobble on the line.
2. **Technical**: `TripwireCounter` maintains `self._counted_track_ids: set[int]`. A crossing only increments `in_count` or `out_count` if `track.track_id not in self._counted_track_ids`.
3. **Aegis Example**: Verified in Phase 2 unit tests (`tests/unit/test_phase2_detection_tracking.py`).
4. **Follow-Up**: *What if a person leaves and re-enters 10 minutes later?* — They receive a new `track_id`, which correctly counts as a new entry.

---

## Category C — Hybrid Occupancy Estimation

### C1. Why is simple object counting insufficient?
1. **Simple**: In dense crowds, people overlap and hide each other, so box detectors miss many people; meanwhile, tripwires accumulate counting errors over time.
2. **Technical**: Detection suffers recall drop under occlusion, while pure flow integration (`∑(in - out)`) exhibits unbounded random-walk drift (`RMSE = 54.3362` in our 900-step simulation).
3. **Aegis Example**: `eval/phase4_ablation.py` demonstrates tracking-only drift vs. hybrid fusion (`RMSE = 2.0245`).
4. **Follow-Up**: *Is 2.0245 RMSE from real CCTV?* — No, it is from a **SIMULATED** (`is_simulated=True`) 900-step ablation.

### C2. What is density estimation?
1. **Simple**: Instead of drawing boxes around individuals, the AI predicts a crowd "heat map" where adding up the map gives the total headcount.
2. **Technical**: Pixel-level regression producing a continuous spatial density map `D(x, y)` whose integral `∬ D(x, y) dx dy` estimates crowd count without individual localization.
3. **Aegis Example**: `DMCountONNXEstimator` in `edge/density/dm_count_onnx.py` integrates the predicted density map (with optional ROI polygon mask).
4. **Follow-Up**: *Can density estimation track individual speed?* — No, which is why we need ByteTrack in sparse/medium scenes.

### C3. What is DM-Count?
1. **Simple**: A crowd-counting neural network (MIT license) built specifically for very dense crowds where individual boxes fail.
2. **Technical**: Distribution Matching for Crowd Counting — uses Optimal Transport loss to match predicted density maps to point annotations without Gaussian kernel smoothing artifacts.
3. **Aegis Example**: Interface implemented in `edge/density/dm_count_onnx.py`, **but live `.onnx` checkpoint inference and real-world MAE/RMSE remain `NOT VERIFIED`**.
4. **Follow-Up**: *Why isn't DM-Count verified yet?* — No verified commercial-safe `.onnx` checkpoint was benchmarked; ShanghaiTech/UCF-QNRF are non-commercial only.

### C4. What is homography?
1. **Simple**: A math transform that converts tilted camera-image pixels into flat top-down real-world metres.
2. **Technical**: A 3×3 projective transformation matrix `H` mapping 2D image coordinates `(u, v, 1)^T` to ground-plane metric coordinates `(x_m, y_m, 1)^T` up to scale `w`.
3. **Aegis Example**: `HomographyCalibrator` in `edge/fusion/homography.py` uses `cv2.findHomography` and projects foot-points via `project_point(u, v)`.
4. **Follow-Up**: *What is the main assumption?* — Assumes people stand on a locally planar ground surface; steep multi-level stairs require separate zones.

### C5. Why are four calibration points required?
1. **Simple**: A 3×3 perspective matrix has 8 independent unknowns, and each 2D point pair gives 2 equations (`x` and `y`), so `4 × 2 = 8` equations are needed.
2. **Technical**: Planar homography has 8 degrees of freedom (9 entries modulo scale). At least 4 non-collinear point correspondences are required for a unique solution.
3. **Aegis Example**: `HomographyCalibrator` validates `len(points) >= 4`, checks non-collinearity, and rejects singular/ill-conditioned matrices (`tests/unit/test_phase4_hybrid_and_homography.py`).
4. **Follow-Up**: *What if an operator clicks 4 points in a straight line?* — Our collinearity check rejects it with a validation error.

### C6. What is a Kalman filter?
1. **Simple**: A smart averaging algorithm that predicts where a number is going and corrects it whenever a noisy measurement arrives.
2. **Technical**: Recursive Bayesian linear-Gaussian estimator minimizing mean-square error by weighting prediction uncertainty (`P + Q`) against measurement noise (`R`) via Kalman gain `K`.
3. **Aegis Example**: `HybridOccupancyEstimator` (`edge/fusion/hybrid_estimator.py`) implements a 1D Kalman filter with `Q = 0.5`, `R = 4.0`.
4. **Follow-Up**: *Why 1D instead of 2D?* — Zone occupancy count is a scalar state; 1D keeps update cost `O(1)` per frame.

### C7. Explain prediction and update steps.
1. **Simple**: Predict adds net people entering minus leaving; Update nudges that count toward the latest density-map reading.
2. **Technical**:
   - **Predict**: `x̂ = max(0, x̂ + (in_delta - out_delta))`, `P = P + Q`.
   - **Update**: `K = P / (P + R)`, `x̂ = max(0, x̂ + K * (z_t - x̂))`, `P = max(1e-9, (1 - K) * P)`.
3. **Aegis Example**: `predict_flow()` and `update_density()` in `edge/fusion/hybrid_estimator.py`.
4. **Follow-Up**: *What happens if `R` is very large?* — `K` becomes small, trusting tripwire flow more than noisy density snapshots.

### C8. Why combine tracking and density estimation?
1. **Simple**: Tracking gives smooth frame-by-frame changes, while density snapshots reset any accumulated counting drift.
2. **Technical**: High-frequency flow deltas (`predict_flow`) capture rapid transitions without density jitter, while periodic density snapshots (`update_density`) anchor the state and bound drift.
3. **Aegis Example**: In `eval/phase4_ablation.py` (SIMULATED), Hybrid RMSE (`2.0245`) beat both Tracking-Only (`54.3362`) and Density-Only (`10.6722`).
4. **Follow-Up**: *How often do density snapshots need to run?* — Periodically (e.g., when regime switches or at intervals), saving ~49.5% simulated compute.

### C9. What happens when tracking fails?
1. **Simple**: If crowd density gets too high or inference gets too slow, the controller switches from tracking to dense density estimation.
2. **Technical**: `RegimeAdaptiveController` (`edge/fusion/regime_switcher.py`) switches `SPARSE -> DENSE` when `density >= 0.72 p/m²` for 3 frames or `inference_ms > 100 ms`.
3. **Aegis Example**: Hysteresis (`θ_low = 0.43` for 5 frames) prevents rapid flapping between modes.
4. **Follow-Up**: *What if a camera disconnects completely?* — `CameraStreamMonitor` marks health `DEGRADED`/`DISCONNECTED` and attempts exponential backoff reconnect.

### C10. How is uncertainty calculated?
1. **Simple**: Using the Kalman filter's variance `P`, we compute a 95% confidence range (`estimate ± 1.96 × standard deviation`).
2. **Technical**: `sigma = sqrt(max(0, P))`, `margin = 1.96 * sigma`, yielding `[max(0, x̂ - margin), x̂ + margin]`.
3. **Aegis Example**: `_build_result()` in `edge/fusion/hybrid_estimator.py` achieved `96.11%` empirical 95% CI coverage in the 900-step simulated ablation.
4. **Follow-Up**: *Why did coverage equal ~96% instead of 95%?* — Finite sample (900 steps) and conservative `Q`/`R` tuning.

### C11. How does the system avoid negative occupancy?
1. **Simple**: Both prediction and update clamp the occupancy estimate and lower confidence bound at zero (`max(0.0, ...)`).
2. **Technical**: Physical headcount is non-negative; clamping at `0.0` prevents negative counts if out-crossings exceed in-crossings due to missed entries.
3. **Aegis Example**: `self._x = max(0.0, ...)` in `predict_flow()` and `update_density()`, and `uncertainty_low = max(0.0, self._x - margin)`.
4. **Follow-Up**: *Does clamping affect variance `P`?* — No, `P` stays bounded below by `1e-9` for numerical stability.

---

## Category D — Crowd Safety

### D1. How do you calculate people per square metre?
1. **Simple**: Divide the estimated crowd count in a zone by the zone's real-world ground area in square metres.
2. **Technical**: Project zone polygon vertices to ground `(x_m, y_m)` via `HomographyCalibrator`, compute `area_m2` with the Shoelace formula, then `density_p_m2 = count / area_m2`.
3. **Aegis Example**: `HomographyCalibrator` enforces `is_calibrated == True` so uncalibrated cameras cannot emit `p/m²`.
4. **Follow-Up**: *What if `area_m2` is zero?* — Rejected during calibration/zone validation.

### D2. What is Level of Service?
1. **Simple**: A standard A-to-F grade (like school grades, where A is empty/free-flowing and F is dangerously jammed) for pedestrian crowd density.
2. **Technical**: Fruin's Pedestrian Level of Service (1971) thresholds: A (`<0.31`), B (`0.31–0.43`), C (`0.43–0.72`), D (`0.72–1.08`), E (`1.08–2.17`), F (`≥2.17 p/m²`).
3. **Aegis Example**: `edge/fusion/homography.py` maps density to LoS A–F, and `θ_high = 0.72` aligns with the LoS C/D boundary.
4. **Follow-Up**: *Which LoS triggers critical water-edge density alerts?* — Default `water_density_threshold = 0.72 p/m²` (LoS D entry).

### D3. How do you detect danger zones?
1. **Simple**: We project each person's foot-point onto the calibrated map and check if it falls inside a restricted, danger, or water-edge polygon.
2. **Technical**: `point_in_polygon()` (ray-casting + boundary segment check) on calibrated ground coordinates `(x_m, y_m)` in `DangerZoneMonitor` (`edge/fusion/danger_zones.py`).
3. **Aegis Example**: Supports `restricted` (`warning`), `danger` (`critical`), and `water_edge` (`critical`) zone types.
4. **Follow-Up**: *What if someone is partially submerged in water and has no foot-point?* — `DangerZoneMonitor` triggers a `water_edge_density` fallback alert when zone density `>= 0.72 p/m²`.

### D4. How does dwell-time detection work?
1. **Simple**: A person must stay inside a danger zone for at least 2 seconds continuously before an alert fires, avoiding false alarms from brief edge touches.
2. **Technical**: `_track_entry_ns[(zone_id, track_id)]` records first entry timestamp; alert fires only when `(timestamp_ns - entry_ns)/1e9 >= dwell_seconds` (default `2.0 s`), and resets immediately if the track exits.
3. **Aegis Example**: Implemented in `DangerZoneMonitor.update()` (`edge/fusion/danger_zones.py`).
4. **Follow-Up**: *Is 2 seconds hardcoded?* — No, `dwell_seconds` is configurable per `DangerZoneConfig`.

### D5. How do you detect congestion?
1. **Simple**: We measure three physical signs of trouble: high crowd pressure (dense + erratic speeds), people pushing in opposite directions, and rapidly rising density.
2. **Technical**: `PhysicsCongestionDetector` computes: (1) `crowd_pressure = ρ × Var(speed)` (`≥ 0.5`), (2) `flow_conflict_ratio` = fraction of pairs with `v_i · v_j < 0` (`≥ 0.25`), and (3) `density_trend = Δρ/Δt` (`≥ 0.2 p/m²/s`).
3. **Aegis Example**: Emits `CongestionEarlyWarning` with `triggered_reasons` and severity (`warning` for 1 breach, `critical` for ≥ 2 or 2× pressure).
4. **Follow-Up**: *Why use dot product `v_i · v_j < 0`?* — Negative dot product means two pedestrians' velocity vectors have an obtuse angle (> 90°), indicating opposing/conflicting flow.

### D6. Why did you use physical indicators instead of claiming learned anomaly detection?
1. **Simple**: Physics formulas are transparent, explainable, and don't need labeled stampede videos (which are rare and ethically sensitive) to train.
2. **Technical**: Learned anomaly detectors are black-box, brittle under domain shift (bathing ghats vs. benchmark datasets), and require non-trivial validation. Deterministic physics metrics give supervisors auditable `triggered_reasons`.
3. **Aegis Example**: Docstring in `edge/fusion/danger_zones.py` explicitly states `"zero learned anomaly detection"`.
4. **Follow-Up**: *Could ML anomaly detection be added later?* — Yes, as an auxiliary signal if field-validated ghat datasets become available.

### D7. How do you prevent repeated alerts?
1. **Simple**: Both the edge zone monitor (30s cooldown) and the backend incident manager (50m / 300s deduplication) suppress duplicate alerts.
2. **Technical**: `DangerZoneMonitor._last_alert_ns` enforces `cooldown_seconds = 30.0` per zone; `IncidentDeduplicator` merges backend incidents matching zone/title within `max_distance_m = 50.0` and `window_seconds = 300.0`, preserving merge history.
3. **Aegis Example**: `backend/incidents/dedup_and_escalation.py`.
4. **Follow-Up**: *Is merged duplicate data lost?* — No, `DedupResult.audit_trail` preserves distance, time delta, and merged IDs.

### D8. How does incident escalation work?
1. **Simple**: If an incident isn't acknowledged in time, the system automatically escalates it from the responder to a supervisor, and then to the control room.
2. **Technical**: `EscalationEngine` checks elapsed time since notification for `Notified` incidents: `≥ 60 s` → `next_candidate`, `≥ 180 s` → `supervisor`, `≥ 300 s` → `control_room`, emitting each level at most once (`_emitted_levels`).
3. **Aegis Example**: `backend/incidents/dedup_and_escalation.py`, tested in `tests/integration/test_phase5_dispatch_and_incidents.py`.
4. **Follow-Up**: *What happens once acknowledged?* — Status moves to `Acknowledged`, stopping further unacknowledged escalations.

---

## Category E — Emergency Response

### E1. How does responder assignment work?
1. **Simple**: The system ranks available responders by travel time (adjusted for crowd congestion), role skill match, current workload, and GPS freshness.
2. **Technical**: `CongestionAwareDispatcher` (`backend/dispatch/osrm_router.py`) computes normalized weighted score: `0.5*eta_norm + 0.2*skill_mismatch + 0.2*workload_norm + 0.1*staleness_norm`.
3. **Aegis Example**: Medical incidents prioritize `Role.medical` responders (`skill_mismatch = 0.0`).
4. **Follow-Up**: *What if no responder has `gps_consent=True`?* — Stale/missing GPS receives maximum staleness penalty or falls back to supervisor manual assignment.

### E2. Why is responder GPS consent required?
1. **Simple**: Tracking staff locations without permission violates privacy; responders must explicitly opt in during their shift.
2. **Technical**: Privacy-by-design and DPDP Act 2023 alignment: `ResponderLocationUpdate` (`backend/contracts.py`) automatically clears `lat = None, lon = None` whenever `gps_consent = False`.
3. **Aegis Example**: Enforced in both `backend/contracts.py` and `backend/pairing.py` (`GPS_SCOPE_NOTE`).
4. **Follow-Up**: *Can someone spoof a responder's GPS?* — `SEC-002` IDOR fix restricts updates to self or `admin`/`supervisor`.

### E3. How do you reject stale GPS data?
1. **Simple**: If a responder's location is older than 2 minutes (120 seconds) or claims to be from the future, we flag or reject it.
2. **Technical**: `ResponderLocationUpdate.is_stale()` checks `(now - location_updated_at) > gps_stale_threshold_seconds` (default `120 s`); `update_location()` (`SEC-010`) rejects timestamps `> now + 30 s` with HTTP `422`.
3. **Aegis Example**: `backend/config.py` and `backend/routes/responders.py`.
4. **Follow-Up**: *Why allow +30s skew?* — Tolerates minor NTP clock drift on mobile devices.

### E4. What is congestion-aware ETA?
1. **Simple**: Instead of assuming a responder walks at full speed through a packed crowd, we increase their estimated arrival time based on how crowded the zone is.
2. **Technical**: `eta_adjusted = eta_base * (1.0 + density_factor * density_p_m2)` (default `density_factor = 0.3`).
3. **Aegis Example**: In `sim/dispatch_benchmark.py` (`SIMULATED`, 120 emergencies), congestion-aware dispatch reduced mean simulated ETA from `174.80 s` to `138.14 s` (`-20.97%`).
4. **Follow-Up**: *Was this tested on live OSRM?* — No, live OSRM routing is `NOT VERIFIED`; the benchmark used `simulated_osrm_model`.

### E5. What is OSRM?
1. **Simple**: Open Source Routing Machine — a fast local map-routing engine that finds walking paths along streets and walkways.
2. **Technical**: C++ routing engine (`osrm-backend`, `BSD-2-Clause`) running Multi-Level Dijkstra (`mld`) with the pedestrian `foot.lua` profile in Docker (`infra/docker-compose.yml`).
3. **Aegis Example**: `OSRMClient` queries `/table/v1/foot` using server-configured `AEGIS_OSRM_URL` (SSRF-hardened in `SEC-003`).
4. **Follow-Up**: *Why use `foot.lua` instead of `car.lua`?* — Responders move on foot through pedestrian ghats and walkways.

### E6. What happens if routing is unavailable?
1. **Simple**: If the OSRM server is down or not configured, Aegis automatically falls back to straight-line Haversine distance at walking speed.
2. **Technical**: `HaversineRouteEstimator` (`backend/dispatch/osrm_router.py`) computes great-circle distance divided by `1.3 m/s` walking speed whenever `OSRMClient` is unconfigured or unreachable.
3. **Aegis Example**: Tested in `tests/integration/test_phase5_dispatch_and_incidents.py`.
4. **Follow-Up**: *What is the limitation of Haversine fallback?* — It ignores buildings, rivers, and barriers, underestimating true path length.

### E7. How does offline synchronization work?
1. **Simple**: If a responder's phone loses internet, their acknowledge/resolve button taps are saved locally and automatically sent once connection returns.
2. **Technical**: `responder-pwa/src/offline/queue.ts` enqueues pending mutations with client timestamps and flushes them in order upon `online` event / reconnection.
3. **Aegis Example**: Implemented in `responder-pwa/` alongside `public/sw.js` (note: browser offline E2E remains `NOT VERIFIED`).
4. **Follow-Up**: *What if the same action is retried twice?* — Handled via idempotency / FSM state validation.

### E8. What is idempotency?
1. **Simple**: Performing the same operation multiple times gives the same result without creating duplicate records or errors.
2. **Technical**: Ensuring repeated retries (e.g., offline queue flush or duplicate alert) converge to a single valid state without side-effect duplication.
3. **Aegis Example**: `IncidentDeduplicator` merges duplicate incident reports, and `EscalationEngine` tracks `_emitted_levels` so each tier fires at most once.
4. **Follow-Up**: *What if an incident is already `Resolved` when an old offline `Acknowledge` arrives?* — `VALID_INCIDENT_TRANSITIONS` rejects invalid backward transitions (`InvalidStateTransitionError`).

---

## Category F — Backend and Full-Stack Architecture

### F1. Why FastAPI?
1. **Simple**: Fast, modern Python web framework that automatically validates data and works cleanly with our Python AI pipeline.
2. **Technical**: ASGI framework with native Pydantic v2 schema validation (`ConfigDict(extra="forbid")`), `Depends()` RBAC injection, and built-in WebSocket support.
3. **Aegis Example**: `backend/main.py` (`FastAPI(title="Aegis Crowd Safety API", version="0.3.0")`).
4. **Follow-Up**: *Why not Django or Node.js?* — FastAPI shares Python with `/edge` contracts and needs far less boilerplate than Django for async WebSockets + typed REST APIs.

### F2. Why PostgreSQL?
1. **Simple**: A reliable, open-source relational database with strong data integrity and spatial extensions.
2. **Technical**: ACID-compliant RDBMS supporting triggers (used for append-only `audit_logs`), foreign keys, and PostGIS spatial indexing.
3. **Aegis Example**: Schema defined in `backend/migrations/001_initial_schema.sql` (9 tables); runtime currently uses `InMemoryAegisRepository` (`live PostgreSQL NOT VERIFIED`).
4. **Follow-Up**: *How is `audit_logs` protected from tampering?* — A `BEFORE UPDATE OR DELETE` PostgreSQL trigger raises an exception.

### F3. What is PostGIS?
1. **Simple**: A PostgreSQL extension that lets the database store and search map shapes like polygons and GPS points.
2. **Technical**: Spatial database extender adding `GEOMETRY`/`GEOGRAPHY` types, GIST spatial indexes, and functions like `ST_Contains` / `ST_DWithin`.
3. **Aegis Example**: `zones` table in `001_initial_schema.sql` uses PostGIS geometry with a GIST spatial index.
4. **Follow-Up**: *Were spatial queries tested against live PostGIS?* — No, live PostgreSQL/PostGIS CRUD is in the `NOT VERIFIED` list.

### F4. Why Valkey?
1. **Simple**: An open-source, in-memory key-value store (forked from Redis) chosen to avoid Redis's restrictive license change.
2. **Technical**: BSD-3-Clause in-memory store (`valkey/valkey:8-alpine`) wire-compatible with Redis for ephemeral GPS TTLs, pub/sub, and distributed rate limiting.
3. **Aegis Example**: Configured in `infra/docker-compose.yml` (ADR-004); pub/sub horizontal scaling and Valkey-backed rate limiting are future production steps.
4. **Follow-Up**: *Why did you reject Redis?* — Redis 7.4+ moved to RSALv2/SSPLv1 source-available licenses (`eval/LICENSE_REGISTRY.md`).

### F5. What is WebSocket?
1. **Simple**: A persistent two-way connection between browser and server so the dashboard updates live without refreshing.
2. **Technical**: Full-duplex TCP upgrade protocol (`RFC 6455`) enabling low-latency server push of JSON telemetry and incident state events.
3. **Aegis Example**: `/ws/dashboard` in `backend/ws.py` measured **14.606 ms (p50)** and **18.520 ms (p95)** E2E latency (`n = 25`).
4. **Follow-Up**: *How do you secure WebSockets?* — JWT validated on handshake; invalid/missing tokens close with `WS_1008_POLICY_VIOLATION` (`SEC-001`).

### F6. What is JWT?
1. **Simple**: A digitally signed JSON token that proves who the user is and what role they have, without needing server session lookups on every request.
2. **Technical**: JSON Web Token (`HS256` HMAC-SHA256) containing `sub`, `username`, `role`, `iat`, and `exp` claims (`UserClaims` in `backend/contracts.py`).
3. **Aegis Example**: Implemented in `backend/auth.py` using Python stdlib `hmac`/`json`/`base64` with `hmac.compare_digest` and `jwt_expires_seconds = 3600`.
4. **Follow-Up**: *Where is the JWT stored in the PWA?* — Currently `localStorage`, which is flagged as open Medium finding `SEC-007`.

### F7. Explain RBAC.
1. **Simple**: Role-Based Access Control — different user roles only get permission to use the features they need.
2. **Technical**: Authorization model mapping `UserClaims.role` to endpoint permissions via FastAPI `require_roles(*allowed_roles)` dependencies.
3. **Aegis Example**: 5 roles (`admin`, `supervisor`, `security`, `medical`, `volunteer`) — e.g., `/api/v1/admin/ping` requires `Role.admin`; camera reconnect allows `admin`/`supervisor`/`security`.
4. **Follow-Up**: *Is RBAC enough to stop IDOR?* — No, responder endpoints also check object ownership (`current_user.sub == responder_id`, `SEC-002`).

### F8. What are REST APIs?
1. **Simple**: Standard HTTP web endpoints (`GET`, `POST`, `PATCH`, `DELETE`) using JSON to read and update resources.
2. **Technical**: Stateless client-server HTTP/JSON interfaces organized by domain resource (`/api/v1/zones`, `/cameras`, `/incidents`, `/responders`, `/dispatch`, `/calibration`, `/analytics`).
3. **Aegis Example**: FastAPI routers under `backend/routes/` with strict Pydantic v2 request/response models.
4. **Follow-Up**: *How do you reject unexpected JSON fields?* — `ConfigDict(extra="forbid")` on request models.

### F9. What is a Progressive Web App?
1. **Simple**: A web app that works like a mobile app—installable on a phone, with offline support via a Service Worker.
2. **Technical**: Web application using a `manifest.webmanifest` and Service Worker (`sw.js`) for asset caching and offline action queueing.
3. **Aegis Example**: `responder-pwa/` (`localhost:5174`) built with React + Vite.
4. **Follow-Up**: *Was offline mode tested in a real mobile browser?* — Not yet; PWA browser offline E2E is in the `NOT VERIFIED` list.

### F10. How do the dashboard and backend communicate?
1. **Simple**: REST APIs for login and button actions (like assigning responders), and WebSockets for live map/count updates.
2. **Technical**: `dashboard/src/api/client.ts` handles authenticated HTTP `fetch` calls (`Authorization: Bearer`), while `useAegisWebSocket.ts` subscribes to `/ws/dashboard`.
3. **Aegis Example**: 5 WebSocket event types: `zone.count_updated`, `capacity.alert`, `incident.state_changed`, `camera.health_changed`, `responder.location_updated`.
4. **Follow-Up**: *How is CORS handled?* — `CORSMiddleware` in `backend/main.py` explicitly allows `localhost:5173` and `5174`.

---

## Category G — Security and Privacy

### G1. Why is face recognition not used?
1. **Simple**: Crowd safety only needs to know *how many* people are in danger and *how fast* they are moving—never *who* they are.
2. **Technical**: Biometric identification creates irreversible privacy/breach liability under India's DPDP Act 2023 without improving density (`p/m²`) or crush-physics accuracy.
3. **Aegis Example**: `YOLOXNanoDetector` emits `label="person"` boxes only; `ByteTracker` uses geometric IoU without Re-ID embeddings.
4. **Follow-Up**: *What if police ask to track one suspect across cameras?* — Out of scope by design; Aegis has no cross-camera Re-ID.

### G2. How are camera frames handled?
1. **Simple**: Frames stay strictly in RAM as temporary byte arrays and are overwritten right after AI inference.
2. **Technical**: `FramePacket.frame_data` enforces `bytes | bytearray`, passes through `BoundedFrameQueue` (max 4), is decoded via `np.frombuffer` / `cv2.imdecode` in RAM, and is never serialized to disk.
3. **Aegis Example**: Burst test of 9 simulated cameras (45 requests) verified **0 frame files written to disk** (`docs/EVALUATION.md`).
4. **Follow-Up**: *How is MediaMTX prevented from recording?* — `infra/mediamtx.yml` sets `hls: no` and `record: no`.

### G3. Why are frames not stored?
1. **Simple**: Storing video creates privacy, consent, and data-breach risks, and isn't needed for real-time safety alerts.
2. **Technical**: Enforces `0s` storage limitation (ADR-006, `docs/privacy.md`), eliminating PII retention at the source.
3. **Aegis Example**: Only anonymized `TelemetryCountEvent` metrics leave `/edge`.
4. **Follow-Up**: *How do you debug without saved video?* — Using synthetic `/sim` replays and anonymized telemetry/audit logs.

### G4. How are phone camera pairing tokens generated?
1. **Simple**: The backend generates a random 256-bit one-time token, shows it as a QR URL, and stores only its SHA-256 hash.
2. **Technical**: `PairingTokenStore` (`backend/pairing.py`) generates a 256-bit cryptographically random token, stores its SHA-256 digest (`_PairingRecord`), and enforces single-use redemption + `hmac.compare_digest`.
3. **Aegis Example**: Emits `https://{lan_ip}:{port}/pair?token=...` and caps frames at `640px @ 2 Hz`.
4. **Follow-Up**: *What security issues remain in `pairing.py`?* — `SEC-008` (LAN HTTPS not enforced in-app + no background token pruning) and `SEC-009` (full-body read before `MAX_FRAME_BYTES`).

### G5. How does authentication work?
1. **Simple**: Users log in with username/password, checked against salted PBKDF2 hashes, and receive a signed JWT valid for 1 hour.
2. **Technical**: `POST /api/v1/auth/login` verifies password using PBKDF2-HMAC-SHA256 (200,000 iterations, 16-byte salt) and issues an HS256 JWT (`exp = iat + 3600`).
3. **Aegis Example**: `backend/auth.py` + `backend/main.py` (`_DEV_SEED_USERS` disabled when `AEGIS_ENV=production`).
4. **Follow-Up**: *What prevents brute-force login?* — `SlidingWindowRateLimiter` (`20 req / 60s` per IP, `SEC-005`).

### G6. What is IDOR?
1. **Simple**: Insecure Direct Object Reference — when one user can read or change another user's data just by changing an ID in the URL.
2. **Technical**: Broken object-level authorization where `responder_id` in `/api/v1/responders/{responder_id}/location` isn't checked against the caller's identity (`current_user.sub`).
3. **Aegis Example**: Fixed in `SEC-002` (`backend/routes/responders.py`): non-`admin`/non-`supervisor` users get `HTTP 403` if `current_user.sub != responder_id`.
4. **Follow-Up**: *How did you verify this fix?* — Automated integration test in `tests/integration/test_phase6_hardening_and_latency.py`.

### G7. What is SSRF?
1. **Simple**: Server-Side Request Forgery — tricking the backend server into making HTTP requests to internal/malicious URLs supplied by the user.
2. **Technical**: Allowing untrusted client input (`osrm_base_url`) to control outbound server HTTP calls (`OSRMClient`).
3. **Aegis Example**: Fixed in `SEC-003` (`backend/routes/dispatch.py`): removed `osrm_base_url` from `CandidatesRequest` (`extra="forbid"`); OSRM URL comes strictly from server config.
4. **Follow-Up**: *Could an attacker still pass `osrm_base_url`?* — Pydantic `extra="forbid"` rejects it with HTTP `422`.

### G8. What are the remaining security findings?
1. **Simple**: Three Medium-severity issues are still open: PWA storing tokens in `localStorage`, phone pairing relying on external HTTPS/lacking cleanup, and upload size checked after reading into RAM.
2. **Technical**: `SEC-007` (`responder-pwa/src/api/client.ts` `localStorage` JWT), `SEC-008` (`backend/pairing.py` TLS & expired record pruning), `SEC-009` (`backend/pairing.py` full-body read before `MAX_FRAME_BYTES = 10 MiB`), plus single-process in-memory rate limiter scope.
3. **Aegis Example**: Documented transparently in `docs/SECURITY_FINDINGS.md`.
4. **Follow-Up**: *How would you fix `SEC-007`?* — Move to `HttpOnly; Secure; SameSite=Strict` cookies via a BFF pattern.

### G9. What is the relevance of India's DPDP Act?
1. **Simple**: India's Digital Personal Data Protection Act (2023) requires collecting only minimal necessary personal data with clear purpose and consent.
2. **Technical**: Aegis aligns engineering-wise with DPDP principles: data minimization (0s video, zero biometrics), purpose limitation (safety/dispatch only), and explicit consent for responder GPS (`docs/privacy.md`).
3. **Aegis Example**: Marked explicitly as **engineering alignment**, not formal legal certification.
4. **Follow-Up**: *Does Aegis store any crowd personal data?* — No, only aggregate counts, densities, and flow metrics.

---

## Category H — Testing and Evaluation

### H1. How did you test the project?
1. **Simple**: Automated Python unit/integration tests, frontend TypeScript/Vite builds, security audits, a live USB webcam benchmark, and clearly labeled computer simulations.
2. **Technical**: Gated Phases 2–6 testing: `pytest` (83 tests against `InMemoryAegisRepository`), `tsc --noEmit` + `vite build` + `npm audit`, `USBCameraAdapter(0)` + `yolox_nano.onnx` hardware run, `/ws/dashboard` latency sampling, and `eval/`/`sim/` harnesses.
3. **Aegis Example**: Final Phase 7 verification ran `python -m pytest` (`83 passed in 37.64s`).
4. **Follow-Up**: *Were `ruff` and `mypy` run?* — Not in this Windows environment (`No module named ruff`/`mypy`), so they remain `NOT VERIFIED`.

### H2. What is RMSE?
1. **Simple**: Root Mean Square Error — measures average prediction error, punishing large mistakes more heavily.
2. **Technical**: `sqrt((1/N) * Σ(y_pred - y_true)^2)`, in the same units as the count (persons).
3. **Aegis Example**: In `eval/phase4_ablation.py` (SIMULATED), Hybrid Kalman RMSE was `2.0245` vs. `54.3362` (tracking-only).
4. **Follow-Up**: *Why use RMSE alongside MAE?* — RMSE highlights large drift spikes more clearly than MAE.

### H3. What is MAE?
1. **Simple**: Mean Absolute Error — the average absolute difference between predicted count and true count.
2. **Technical**: `(1/N) * Σ|y_pred - y_true|`. Standard metric for crowd-counting benchmarks (ShanghaiTech, UCF-QNRF).
3. **Aegis Example**: DM-Count MAE/RMSE on real crowd datasets remain `NOT VERIFIED` (`docs/EVALUATION.md`).
4. **Follow-Up**: *Why not claim ShanghaiTech MAE from the DM-Count paper?* — Because we have not benchmarked an actual `.onnx` DM-Count checkpoint in Aegis.

### H4. What is precision and recall?
1. **Simple**: Precision is "how many detected boxes were actually people"; Recall is "how many actual people did we manage to detect."
2. **Technical**: `Precision = TP / (TP + FP)`, `Recall = TP / (TP + FN)`.
3. **Aegis Example**: Raising `conf_threshold` above `0.25` increases precision but lowers recall in occluded crowds.
4. **Follow-Up**: *Which matters more for crowd safety?* — High recall is critical so dense crowds aren't undercounted; density estimation compensates when detector recall drops.

### H5. What is F1-score?
1. **Simple**: A single combined score (harmonic mean) balancing precision and recall.
2. **Technical**: `F1 = 2 * (Precision * Recall) / (Precision + Recall)`.
3. **Aegis Example**: Useful when tuning `conf_threshold` and `nms_threshold` on labeled validation frames (future field validation).
4. **Follow-Up**: *Why harmonic mean instead of arithmetic mean?* — It penalizes extreme imbalance (e.g., 100% recall with 10% precision).

### H6. What is p95 latency?
1. **Simple**: 95th-percentile latency — 95% of requests/frames finish faster than this time, showing worst-case tail responsiveness.
2. **Technical**: The value below which 95% of ordered latency observations fall, capturing jitter/GC/scheduling spikes better than mean latency.
3. **Aegis Example**: YOLOX-Nano USB webcam `p95 = 14.86 ms` (`p50 = 11.61 ms`); WebSocket E2E `p95 = 18.520 ms` (`p50 = 14.606 ms`).
4. **Follow-Up**: *Why report p50 and p95 instead of just average?* — Averages hide occasional latency spikes that stall real-time streams.

### H7. How did you benchmark CPU usage?
1. **Simple**: Using `psutil` to measure system-normalized CPU percentage and process RAM (RSS) while running real ONNX inference.
2. **Technical**: Sampled process RSS (MB) and CPU % across 60 USB webcam frames (`220.60 MB` RSS, `70.6%` CPU) and 1/4/9 simulated streams in `eval/phase6_multicam_bench.py` (`~128.8 MB` RSS, `72.9–73.9%` CPU).
3. **Aegis Example**: Also tested `CPUAwareScheduler` skipping 3 of 60 frames with `0` queue drops.
4. **Follow-Up**: *Why was RSS lower in `phase6_multicam_bench.py` (128 MB) than the USB run (220 MB)?* — USB run included OpenCV `CAP_DSHOW` camera buffers and full pipeline overhead.

### H8. What are the limitations of simulated benchmarks?
1. **Simple**: Simulations prove our math and code logic work, but they don't include real-world lighting, glare, camera noise, or human unpredictability.
2. **Technical**: Synthetic data (`is_simulated=True`) assumes idealized noise models (`eval/phase4_ablation.py`), idealized pedestrian speeds (`sim/dispatch_benchmark.py`), and synthetic frames (`phase6_multicam_bench.py`) without physical USB/RTSP network jitter.
3. **Aegis Example**: Every simulated metric is explicitly labeled `SIMULATED` in `docs/EVALUATION.md` and `REPORT.md`.
4. **Follow-Up**: *Are simulated results useless then?* — No, they validate algorithmic stability, Kalman convergence, and dispatch policy logic before expensive field trials.

### H9. Which components were tested on physical hardware?
1. **Simple**: The USB webcam (`USBCameraAdapter(0)`) running real YOLOX-Nano ONNX CPU inference and ByteTrack on Windows 11, plus the browser dashboard.
2. **Technical**: Windows 11 (16 logical CPUs, 15.65 GB RAM) running `CAP_DSHOW` webcam capture (29.98 FPS baseline, 28.69 FPS full pipeline) and live Chrome/browser verification of `dashboard` (`4` zones, `3` cameras, `0` errors).
3. **Aegis Example**: Documented in `docs/EVALUATION.md` Sections 4, 5, and 6.
4. **Follow-Up**: *Were 9 physical cameras tested?* — No; the 9-stream benchmark used `SimulatedCameraAdapter` with real ONNX CPU inference.

### H10. Which integrations remain unverified?
1. **Simple**: Live PostgreSQL, live OSRM, live RTSP/MediaMTX, physical phone pairing, live DM-Count weights, live Web Push/Telegram, offline PWA E2E, real multi-cam/ghat field trials, and `ruff`/`mypy`.
2. **Technical**: All **12 `NOT VERIFIED` items** in `docs/EVALUATION.md` Section 13 (preserved identically in `REPORT.md` and `DELIVERY_SUMMARY.md`).
3. **Aegis Example**: Backend tests ran against `InMemoryAegisRepository` and dispatch used `HaversineRouteEstimator` / `simulated_osrm_model`.
4. **Follow-Up**: *Which of those 12 is highest priority next?* — Live `PostgresPostGISRepository` CRUD + `OSRMClient` container integration.
