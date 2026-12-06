# CROWDGUARD AI — STAGE 5.0: BASELINE INSPECTION AND MEASUREMENT REPORT

**Baseline Commit/State:** Stage 4.2 Verified Baseline (`99 passed` backend/system, `10 passed` privacy, `2 passed` Vitest)  
**Measurement Date:** 2026-12-06

---

## 1. Hardware & Software Environment

| Component | Measured Value |
| :--- | :--- |
| **OS** | `Windows-11-10.0.26200-SP0` |
| **Processor** | `Intel64 Family 6 Model 186 Stepping 2, GenuineIntel` (12 physical / 16 logical cores) |
| **RAM** | `15.65 GB` total (`4.94 GB` available at baseline) |
| **Disk** | `269.3 GB` total (`105.0 GB` free) |
| **Python** | `3.14.0` |
| **PyTorch** | `2.14.1+cpu` (`CUDA: False`, `torch.get_num_threads() = 12`) |
| **ONNX Runtime** | `1.32.0` (`['AzureExecutionProvider', 'CPUExecutionProvider']`) |
| **OpenVINO** | Unavailable (`No module named 'openvino'`) |
| **OpenCV** | `4.14.0` |
| **Ultralytics** | `8.4.185` |

---

## 2. Model Weights & Sample Media Inventory

- `models/person-detector.pt` — `5.35 MB` (PyTorch FP32 YOLOv8 weights)
- `models/person-detector.onnx` — `10.24 MB` (ONNX FP32 export)
- `samples/demo_crowd.mp4` — `1.14 MB`, `640×360` (`45` frames evaluated)
- `samples/demo.mp4` — `1.14 MB`
- `samples/crossing_test.mp4` — `0.14 MB`

---

## 3. Single-Stream Inference Baseline (`samples/demo_crowd.mp4`, 45 frames, `640×360`, `imgsz=640`, `classes=[0]`, `tracker="bytetrack.yaml"`)

Measured via `vision/benchmark_inference.py` and isolated `PersonTracker` timing:

| Metric | PyTorch CPU (`.pt`) | ONNX Runtime CPU (`.onnx`) | OpenVINO |
| :--- | :---: | :---: | :---: |
| **Available** | Yes | Yes | No (`openvino` not installed) |
| **Load Time (ms)** | `42.44` | `78.20` | — |
| **Warmup Time (ms)** | `4293.37` | `395.23` | — |
| **Throughput (FPS)** | `26.42` | `24.57` | — |
| **Mean Latency (ms)** | `37.20` | `35.72` | — |
| **p50 Latency (ms)** | `31.77` | — | — |
| **p95 Latency (ms)** | `52.75` (`39.12` post-warmup) | `46.26` | — |
| **p99 Latency (ms)** | `40.77` (post-warmup) | — | — |
| **CPU Utilization Mean** | `70.7%` | `99.9%` | — |
| **RSS Before → Peak (Delta)** | `277.0 → 432.9 MB` (`+156.0 MB`) | `417.0 → 539.5 MB` (`+122.5 MB`) | — |
| **Equivalence vs PyTorch** | Baseline | `P=0.9139`, `R=1.0`, `mIoU=0.9863`, `MAE=0.289` | — |

- **Worker Connect / First-Online Latency (`CameraStreamWorker`):** `51.1 ms`.

---

## 4. Live Server API Baseline (`http://127.0.0.1:8080`, Uvicorn `task-4098`)

| Endpoint | Status | Min (ms) | p50 (ms) | Avg (ms) | p95 (ms) | Max (ms) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `GET /healthz` | `200` | `2.56` | `3.34` | `52.17` | `27.64` | `436.18` (cold) |
| `GET /api/v1/auth/status` | `200` | `2.63` | `15.19` | `12.91` | `21.24` | `28.47` |
| `GET /connect` | `200` | `3.79` | `4.87` | `28.53` | `24.75` | `222.01` |
| `GET /api/v1/health` (unauth) | `401` | `2.93` | `4.50` | `8.76` | `21.98` | `22.70` |

---

## 5. Identified Architecture & Performance Bottlenecks (Pre-Stage 5.1)

1. **Per-Worker Model Duplication:** Each `CameraStreamWorker` and `MobileCameraWorker` instantiates its own `PersonTracker` (`~156 MB` RSS per PyTorch worker), causing linear RAM growth with multi-camera count.
2. **Unthrottled Live Capture Loop:** `CameraStreamWorker._run` runs back-to-back without adaptive frame pacing on live streams, saturating CPU under multi-camera load.
3. **No Central / Fair Multi-Camera Scheduler:** Workers compete freely for CPU threads without queue depth visibility, adaptive frame skipping, or critical-alert camera prioritization.
4. **Sync `mjpeg_frames` Generator & 1s `/ws/live` Loop:** `mjpeg_frames` sleeps synchronously when `get_jpeg()` is `None`; `websocket_live` re-queries `AdminAccount`, `escalate_stale_alerts`, and all cameras every 1.0s per client.
5. **Untracked Live `ModelRegistry` Latency:** `ModelRegistry` (`yolov8-person-baseline`) does not record live inference latency from `PersonTracker`.
6. **Physical Camera Hardware:** Physical USB/RTSP multi-camera performance remains `NOT TESTED` without attached physical cameras.
