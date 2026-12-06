# CROWDGUARD AI — STAGE 5.3: ADVANCED CROWD INTELLIGENCE REPORT

**Core Modules:** `vision/analytics.py`, `vision/motion.py`, `backend/app/vision_bridge.py`  
**Privacy Guarantee:** Anonymous camera-scoped integer track IDs and aggregate scene-level statistics only; zero biometric/facial recognition and zero cross-camera Re-ID.

---

## 1. Enhancements Implemented

### 1.1 Crowd Density & Trend Intelligence (`vision/analytics.py`)
- Added `capacity_utilization` (`occupancy / max_occupancy`, capped at `2.0`), `occupancy_growth_rate` (people/sec over rolling `30`-sample window), and `density_trend` (`"rising" | "falling" | "stable"`).
- Preserved strict calibration separation: `density_sqm` is computed only when `ZoneConfig.is_calibrated == True` (otherwise `None`).

### 1.2 Crowd-Flow, Bottleneck, Surge & Flow-Collapse Detection
- Preserved per-zone directional flow (`dominant_flow_deg`, `flow_coherence`), counterflow detection (`counterflow_ratio`, `counterflow_detected`), bottleneck buildup (`bottleneck_detected` requiring high occupancy + stagnant speed + positive net inflow + persistence), and stationary accumulation (`stationary_accumulation`).
- Added `crowd_surge_detected` (rapid positive occupancy jump + growth rate `>= 0.4/s`) and `flow_collapse_detected` (EMA speed dropping `<= 40%` of recent peak while `occupancy >= 3`).
- Fixed dwell flicker & memory leaks: added `1.5s` grace period before clearing `_zone_enter_ts` on missed detection frames and `5.0s` pruning on `_crossed_cooldown`.

### 1.3 Tripwire Intelligence
- Extended `TripwireMetrics` with `imbalance` (`entries - exits`) and `congestion_flag` (`|imbalance| >= 10`), exposed in `get_live_telemetry`.

### 1.4 Explainable Scene Events (`detect_scene_events`)
- Added `detect_scene_events(zone_metrics, camera_id)` emitting structured `scene_events` in `get_live_telemetry` for: `crowd_surge`, `flow_collapse`, `counterflow_escalation`, `bottleneck_buildup`, `stationary_accumulation`, and `restricted_zone_occupancy`.
- Every event explicitly labels `confidence_type: "heuristic_evidence_score"` (never presented as a statistically calibrated probability) alongside `supporting_signals`, `thresholds_crossed`, and `recommended_action`.

---

## 2. Verification Results

- `pytest tests/backend/test_stage5_3_crowd_intelligence.py tests/backend/test_crowd_flow.py tests/backend/test_counting_and_density.py tests/backend/test_rules_and_alerts.py -v`: **`10 passed`**.
