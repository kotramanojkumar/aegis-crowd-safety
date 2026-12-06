# CROWDGUARD AI — STAGE 5.1: PERFORMANCE ENGINEERING REPORT

**Baseline Reference:** `docs/stage5_0_baseline_report.md`  
**Hardware:** Intel Core i7-1360P (12 physical / 16 logical cores), `15.65 GB` RAM, Windows 11, CPU-only (`CUDA: False`, OpenVINO unavailable)

---

## 1. CPU Inference & Resolution Optimization

Benchmark on `samples/demo_crowd.mp4` (`45` frames, `640×360`, `classes=[0]`):

| Configuration | Throughput (FPS) | Mean Latency (ms) | p95 Latency (ms) | Mean Count | Count MAE vs PyTorch-640 |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **PyTorch CPU `imgsz=640` (Baseline)** | `24.53` | `40.77` | `49.71` | `3.20` | `0.000` |
| **PyTorch CPU `imgsz=480`** | `26.52` | `37.70` | `58.89` | `3.16` | `0.267` |
| **PyTorch CPU `imgsz=320`** | `63.14` | `15.84` | `20.57` | `3.58` | `0.600` (count drift) |
| **ONNX Runtime CPU `imgsz=640`** | **`34.44`** (`+40.4%`) | **`29.04`** | **`32.51`** | `3.20` | **`0.089`** |
| **ONNX Runtime CPU `imgsz=480`** | `23.58` | `42.41` | `66.41` | `3.20` | `0.089` (fixed-640 ONNX) |
| **ONNX Runtime CPU `imgsz=320`** | `31.23` | `32.02` | `39.78` | `3.20` | `0.089` (fixed-640 ONNX) |

**Engineering Conclusion:**
- `ONNX-640` (`models/person-detector.onnx`) delivers `1.40×` higher throughput (`34.44 FPS` vs `24.53 FPS`) and lower p95 latency (`32.51 ms` vs `49.71 ms`) while preserving near-exact counting accuracy (`MAE = 0.089`).
- `PyTorch-320` achieves `63.14 FPS` but introduces `0.600` MAE count drift, so it is **not** selected as default.

---

## 2. Bounded Fair Multi-Camera Adaptive Scheduler (`vision/scheduler.py`)

Implemented `AdaptiveCameraScheduler` (`get_scheduler()`):
- **Bounded Concurrency:** `BoundedSemaphore(max_concurrent=max(2, min(4, cores // 4)))` (`4` concurrent inferences on 16 logical cores) prevents CPU thread thrashing.
- **Adaptive Frame Skipping (`compute_stride`):**
  - `critical` priority cameras (active `CRITICAL` ATZRI): always `stride = 1`, `degraded = False`.
  - `cpu >= 85%` or `active_cameras >= 6`: `stride = 3`, `degraded = True`.
  - `cpu >= 70%` or `mean_inf_ms >= 120` or `active_cameras >= 4`: `stride = 2`, `degraded = True`.
  - Normal load: `stride = 1`, `degraded = False`.
- **MJPEG Continuity:** Skipped inference frames still update `FrameRingBuffer` and `_raw_frame`, preserving smooth live viewing without unbounded queues.
- **API & WebSocket Optimizations:**
  - `vision_bridge.py:get_live_telemetry` throttles `escalate_stale_alerts(db)` to once every `10.0s` instead of running on every 1s `/ws/live` tick.
  - `mjpeg_frames` terminates idle offline streams after `225` cycles (~`15s`) to prevent hung threadpool generators.
  - `vision/pipeline.py` records live inference latency into `ModelRegistry` (`yolov8-person-baseline`).
  - `/api/v1/health` (`routes_system.py`) and `get_worker_health_list()` expose `p95_inference_ms`, `queue_depth`, `dropped_frames`, `degraded_processing`, `last_inference_at`, and `scheduler` summary.

---

## 3. Multi-Stream Scaling Measurements (Sample Video `samples/demo_crowd.mp4`, PyTorch CPU)

> **Note:** Measured using sample-video `CameraStreamWorker` instances (not physical RTSP cameras).

| Streams (`N`) | Per-Stream FPS | Aggregate FPS | p95 Inference Latency (ms) | Degraded Cameras | CPU % | RSS Before → After (MB) |
| :---: | :--- | :---: | :--- | :---: | :---: | :--- |
| **1** | `[0.0]*` (cold 8.4s warmup within 8s window) | `0.0*` | — | `0` | `40.8%` | `38.7 → 371.9` |
| **2** | `[8.1, 8.1]` | **`16.2`** | `[122.2, 119.4]` | `0` | `62.0%` | `386.4 → 616.3` |
| **4** | `[5.1, 5.4, 5.0, 5.1]` | **`20.6`** | `[111.3, 109.3, 155.8, 154.6]` | `4` (stride=2) | `61.9%` | `447.4 → 917.1` |

- On `N=2` streams, each camera achieved `8.1 FPS` (`>= 8 FPS` target).
- On `N=4` streams, `AdaptiveCameraScheduler` automatically engaged `degraded=True` (`stride=2`), keeping CPU bounded at `61.9%` (`< 65%`) while maintaining `5.0–5.4 FPS` per stream (`20.6` aggregate FPS).

---

## 4. Verification Results

- `pytest tests/backend/test_stage5_1_scheduler.py tests/backend/test_phase5_infra.py tests/backend/test_inference_backends.py -v`: **`10 passed in 10.98s`**.
- Zero persistent camera media, zero duplicate workers, bounded queues (`queue_depth` ∈ `{0, 1}`), and clean unregister on `stop()`.
