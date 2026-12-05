# Phase 4: Advanced AI and Predictive Crowd Intelligence

## Overview
Phase 4 introduces confidence-aware, privacy-preserving predictive crowd intelligence on CPU-friendly hardware (Intel i7-1360P / Iris Xe, zero NVIDIA CUDA dependencies), preserving the verified PyTorch YOLO + ByteTrack baseline.

## Modules Implemented
1. **Confidence-Aware Decision Engine & Model Registry (`vision/ai_orchestrator.py`)**:
   - `ConfidenceEnvelope` wraps AI outputs with `confidence`, `uncertainty`, `model_id`, `model_version`, `timestamp`, `input_freshness`, `camera_quality`, `contributing_factors`, and `unavailable_reason`.
   - `ModelRegistry` tracks 5 registered models (`yolov8-person-baseline`, `crowd-density-v2`, `congestion-predictor-v2`, `crowd-anomaly-v1`, `atzri-adaptive-v2`) with runtime health, mean/p95 latency, CPU/RAM metrics, and explicit limitations.
2. **Advanced Density Estimation (`AdvancedDensityEstimator` in `vision/predictive_ai.py`)**:
   - Camera-quality-aware density estimation, occupancy uncertainty bounds (`±`), capacity utilization, and 4×4 spatial heatmap from anonymous normalized centroids (no frames stored).
3. **Predictive Congestion (`PredictiveCongestionEngine`)**:
   - Evaluates 1, 3, and 5 minute prediction horizons using occupancy, capacity utilization, smoothed trend slope, inflow/outflow, counterflow, stationary accumulation, and environmental risk. Flags short-history intervals (`<5`) explicitly.
4. **Crowd-Level Anomaly Detection (`CrowdAnomalyDetector`)**:
   - Aggregate statistical Z-score detection over density shifts, flow reversals, and stationary accumulation. Suppresses triggers on degraded cameras and requires operator verification (`POST /api/v1/ai/anomalies/{zone_id}/verify`). Never profiles individuals or infers intent.
5. **Adaptive ATZRI v2 (`compute_adaptive_atzri_v2`)**:
   - Versioned (`2.0-adaptive`) bounded fusion of baseline ATZRI + predictive congestion boost (`<= +8`) + anomaly boost (`<= +7`) with confidence attenuation on stale/degraded inputs.
6. **Reproducible Evaluation & Datasets (`vision/benchmark_phase4.py`, `docs/phase4_benchmark_results.json`)**:
   - Evaluates 6 ablation strategies (A–F) on controlled synthetic congestion/degraded-camera scenarios.
   - Public datasets (ShanghaiTech, UCF-QNRF, NWPU-Crowd, PETS2009, MOT17) provide head/box/tracking annotations only and **do not** include ground-truth emergency risk labels; therefore emergency risk/congestion evaluation uses controlled synthetic scenarios.

## APIs & Dashboard (`backend/app/routes_ai.py`, `frontend/src/ATZRIPanel.tsx`)
- `GET /api/v1/ai/models`, `GET /api/v1/ai/zones/intelligence`, `POST /api/v1/ai/anomalies/{zone_id}/verify`, `GET /api/v1/ai/benchmarks`.
- `ATZRIPanel.tsx` displays Model Health, 1m/3m/5m Congestion Forecasts, Anomaly Verification controls, and Confidence/Quality badges.
