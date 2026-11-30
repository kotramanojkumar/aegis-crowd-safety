# Evaluation Results

**Status: Phase 7 Consolidated Evaluation Report (Measured, Simulated, and Unverified Scope Separated).**

This document records **only genuinely measured and observed values** from Phases 2–6 alongside clearly labeled **simulated (`is_simulated=True`)** ablations and an explicit **`NOT VERIFIED`** section. No engineering targets from [metrics.md](./metrics.md) are claimed as achieved unless backed by observed measurements below.

---

## 1. Automated Verification & Build Gates (Measured)

### 1.1 Unit & Integration Test Suite
- **Command / Scope**: `pytest` across unit and integration suites
- **Observed Result**: **`83 passed in 32.02s`** (`0` failed, `0` warnings)

### 1.2 Frontend Builds & Dependency Audits
- **`dashboard`** (`tsc --noEmit` + `vite build`): exit code `0`
- **`responder-pwa`** (`tsc --noEmit` + `vite build`): exit code `0`
- **`npm audit`**: `0 vulnerabilities` across `dashboard` and `responder-pwa`

---

## 2. Measured Hardware & End-to-End Benchmarks

### 2.1 Live Hardware USB Webcam + Edge Vision Pipeline
- **Host Environment**: Windows 11, 16 logical CPUs, 15.65 GB RAM
- **Camera Adapter**: `USBCameraAdapter(0)` (`CAP_DSHOW` backend)
- **Model**: `models/yolox_nano.onnx` (Apache-2.0, SHA-256 `C789161ED43C8269FCD4E67C67EEEB4E80C622DA2EB296A20BC6007BD18A0B7D`)

| Run Configuration | Frames | Throughput | Latency | CPU / Memory | Notes |
| :--- | :---: | :--- | :--- | :--- | :--- |
| **Capture-Only** (`USBCameraAdapter(0)`, `CAP_DSHOW`) | 60 | **29.98 FPS** | `p50 = 32.53 ms` | — | Raw camera capture baseline |
| **Full `EdgeVisionPipeline`** (`yolox_nano.onnx`) | 60 | **28.69 FPS** | `p50 = 11.61 ms`, `p95 = 14.86 ms` | System-normalized CPU `avg = 70.6%`, RSS `220.60 MB` | `57/60` processed, `3` scheduler-skipped, `0` queue-dropped |

### 2.2 Multi-Camera CPU Scalability (`eval/phase6_multicam_bench.py`)
- **Configuration**: `is_simulated=True` camera streams + **real** `models/yolox_nano.onnx` inference on CPU

| Streams | Per-Stream FPS | Aggregate FPS | Inference Latency (`p50`) | Inference Latency (`p95`) | CPU | RSS |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1 stream** | **96.12 FPS/stream** | 96.12 agg | `10.31 ms` | `11.89 ms` | `72.90%` | `128.52 MB` |
| **4 streams** | **25.30 FPS/stream** | **101.20 agg** | `9.63 ms` | `11.98 ms` | — | — |
| **9 streams** | **10.93 FPS/stream** | **98.36 agg** | `9.85 ms` | `12.60 ms` | — | — |

### 2.3 End-to-End Telemetry → WebSocket Latency
- **Sample Size**: `n = 25` telemetry events
- **Observed Latency**: **`p50 = 14.606 ms`**, **`p95 = 18.520 ms`**

---

## 3. Simulated Ablation Studies (`is_simulated=True`)

> [!IMPORTANT]
> All metrics in this section were generated under **synthetic simulation (`is_simulated=True`)** and validate algorithmic behavior only. They do **not** represent field accuracy on real crowds or physical bathing ghats.

### 3.1 Phase 4 Hybrid Kalman Fusion & Regime Switching (`eval/phase4_ablation.py`)
- **Horizon**: 900 steps (`is_simulated=True`)
- **Count Estimation RMSE**:
  - `tracking_only`: **`54.3362`**
  - `density_only`: **`10.6722`**
  - `hybrid_kalman`: **`2.0245`**
- **Uncertainty Calibration**: **`96.11%`** empirical 95% confidence-interval coverage
- **Compute Efficiency**: Regime switching achieved **`49.5%`** simulated compute-unit savings

### 3.2 Phase 5 Congestion-Aware Dispatch (`sim/dispatch_benchmark.py`)
- **Scenario**: 120 simulated emergencies (`is_simulated=True`)
- **Mean Simulated ETA**:
  - `nearest_by_distance`: **`174.80 s`**
  - `congestion_aware`: **`138.14 s`** (**`-20.97%`** simulated ETA reduction)

---

## 4. Explicit `NOT VERIFIED` Items

The following components, integrations, and accuracy claims were **NOT VERIFIED** in Phases 2–6 and must not be represented as tested or production-validated:

1. **DM-Count Live `.onnx` Weights & Crowd-Counting Accuracy**: No live DM-Count `.onnx` checkpoint was benchmarked; ShanghaiTech (Part A/B) and UCF-QNRF MAE/RMSE remain **NOT VERIFIED**.
2. **Live PostgreSQL / PostGIS Persistence**: End-to-end runtime against a live PostgreSQL + PostGIS instance (and Alembic/SQL migrations) is **NOT VERIFIED** (tests ran against the in-memory repository).
3. **Live OSRM Pedestrian Routing (`foot.lua`)**: Live HTTP routing against a running `osrm-backend` container is **NOT VERIFIED** (only fallback/mocked routing paths were exercised).
4. **Live RTSP / MediaMTX Ingest**: Streaming from physical IP cameras through `mediamtx.exe` (`RTSPCameraAdapter`) is **NOT VERIFIED**.
5. **Physical Phone LAN HTTPS Pairing**: End-to-end camera capture from a physical smartphone browser over `mkcert` LAN HTTPS is **NOT VERIFIED**.
6. **Live Web Push (`pywebpush`) & Telegram Bot Delivery**: Real VAPID push delivery to a browser/device and live Telegram Bot API alerts are **NOT VERIFIED**.
7. **Field Bathing-Ghat Accuracy**: Real-world crowd detection, density estimation, and occlusion/glare robustness at operational bathing ghats are **NOT VERIFIED**.

---

## Rules for Updating This Document
1. Only record numbers directly observed from `/eval`, `/sim`, or test/benchmark runs against committed code.
2. Always include exact hardware specs, runtime context, and whether the input was real hardware or synthetic (`is_simulated=True`).
3. Never extrapolate unverified targets into achieved metrics, and never remove unverified items from the `NOT VERIFIED` section without observed evidence.
