# Phase 2.1 & 2.2 Report: Inference Optimization & Per-Zone Crowd Flow

## 1. Phase 2.1 — Inference Benchmark Report

- **Hardware:** `Windows-11-10.0.26200-SP0`, `Intel64 Family 6 Model 186 Stepping 2` (12 physical / 16 logical cores, 15.65 GB RAM).
- **Test Input:** `samples/demo_crowd.mp4` (`640x360`, 45 frames, `imgsz=640`, `classes=[0]`, `tracker="bytetrack.yaml"`).
- **Raw Output:** [inference_benchmark_results.json](inference_benchmark_results.json)

### Performance & Hardware Comparison

| Backend | Available | Load (ms) | Warmup (ms) | FPS | Mean Latency (ms) | p95 Latency (ms) | CPU % | Peak RSS (MB) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| **PyTorch (`pytorch`, default)** | Yes | 25.45 | 8490.29 | **20.61** | **48.03** | **57.54** | 57.4% | 433.3 |
| **ONNX Runtime CPU (`onnx`)** | Yes | 107.38 | 1084.23 | 5.33 | 166.58 | 187.10 | 57.0% | 528.2 |
| **OpenVINO (`openvino`)** | No (`openvino` not installed) | — | — | — | — | — | — | — |

### Detection Equivalence vs. PyTorch Baseline
- **ONNX Runtime (`person-detector.onnx`):** Precision `0.9139`, Recall `1.0`, Mean IoU `0.9863`, Mean Abs Confidence Diff `0.0096`, Count MAE `0.289` persons/frame.

### Recommended Backend
- **Recommendation:** Keep **`pytorch`** as the production default (`CS_INFERENCE_BACKEND=pytorch`). On this Intel i7-1360P CPU, PyTorch achieved **20.61 FPS** (`48.03 ms` mean) vs **5.33 FPS** (`166.58 ms` mean) for ONNX Runtime CPU (`onnxruntime 1.32.0 CPUExecutionProvider`). Config-based selection (`CS_INFERENCE_BACKEND=pytorch|onnx|openvino`) with automatic PyTorch fallback is implemented in `vision/pipeline.py` (`PersonTracker`).

---

## 2. Phase 2.2 — Per-Zone Crowd Flow Intelligence

Implemented in `vision/analytics.py` (`CrowdAnalyticsEngine`, `FlowConfig`, `ZoneMetrics`), `backend/app/vision_bridge.py`, `backend/app/routes_analytics.py` (`GET /api/v1/analytics/flow`), and `frontend/src/ZonesPanel.tsx`.

### Metrics & Limitations
1. **Directional Flow (`dominant_flow_deg`, `flow_coherence`):** Mean unit velocity angle and vector coherence `[0, 1]` of tracks inside each zone polygon. *Limitation:* Normalized image-plane coordinates unless homography perspective calibration is configured.
2. **Counterflow (`counterflow_ratio`, `counterflow_detected`):** Fraction of moving tracks opposing the zone's dominant flow (`cos(theta) < -0.25`), EMA-smoothed (`alpha=0.35`) and requiring `persistence_frames=3` consecutive frames above `counterflow_threshold=0.30`.
3. **Zone Entry/Exit Flow (`zone_entries`, `zone_exits`, `net_flow`):** Tracks entering and exiting each polygon boundary independently.
4. **Persistent Congestion (`persistent_congestion`):** Triggered only when occupancy `>= 75%` of `max_occupancy` AND EMA speed `<= 0.03` norm/s persists for `persistence_frames`.
5. **Bottleneck Indicator (`bottleneck_detected`):** Triggered when occupancy `>= 70%`, EMA speed `<= 0.03`, AND `zone_entries > zone_exits` persists for `persistence_frames`.
6. **Stationary Accumulation (`stationary_accumulation`):** Triggered when `occupancy >= 3` and EMA speed `<= 0.03` persists for `persistence_frames`.
7. **Measurement Quality (`flow_confidence`):** `[0, 1]` combining stream `reliability`, `is_calibrated` factor (`1.0` calibrated vs `0.75` uncalibrated), and sample occupancy.

*Disclaimer:* These indicators measure observed flow, congestion, and accumulation patterns; they do not claim crowd-crush or disaster prediction without ground-truth validation.
