# Evaluation Report — Aegis Crowd Safety

**Document Scope**: Phases 2–6 Consolidated Verification, Benchmarks, Simulations, and Unverified Scope

> [!IMPORTANT]
> This report strictly separates **measured hardware/software results** from **synthetic simulations (`is_simulated=True`)** and **unverified integrations (`NOT VERIFIED`)**. No unverified component or simulated metric is claimed as field-validated.

---

## 1. Testing Methodology

Verification across Phases 2–6 followed a gated methodology:
1. **Automated Unit & Integration Testing**: `pytest` suite covering backend auth, RBAC, IDOR, SSRF, rate limiting, WebSocket auth, pairing, telemetry ingest, fusion math, and dispatch logic against `InMemoryAegisRepository`.
2. **Frontend Type Checking, Build & Dependency Audits**: `tsc --noEmit`, `vite build`, and `npm audit` across `dashboard` and `responder-pwa`, plus browser verification of the running dashboard.
3. **Real Hardware & ONNX Inference Benchmarks**: Local CPU inference using `models/yolox_nano.onnx` (Apache-2.0, SHA-256 `C789161ED43C8269FCD4E67C67EEEB4E80C622DA2EB296A20BC6007BD18A0B7D`) with a physical USB webcam (`USBCameraAdapter(0)`, `CAP_DSHOW`) and simulated multi-camera streams (`eval/phase6_multicam_bench.py`).
4. **Synthetic Algorithmic Ablations (`is_simulated=True`)**: Deterministic simulations for occupancy fusion (`eval/phase4_ablation.py`) and congestion-aware dispatch (`sim/dispatch_benchmark.py`).
5. **End-to-End Telemetry & Security Verification**: WebSocket latency sampling, simulated camera API burst ingestion (verifying zero disk writes), and security regression tests.

---

## 2. Unit and Integration Test Results (Phases 2–6)

| Phase | Automated Test Result | Key Verification Scope |
| :---: | :--- | :--- |
| **Phase 2** | **40 passed** | Core contracts, `USBCameraAdapter` / `EdgeVisionPipeline`, YOLOX-Nano ONNX inference |
| **Phase 3** | **46 passed** | Backend REST routes, zones/cameras, dashboard & PWA builds, browser zone/camera rendering |
| **Phase 4** | **62 passed** | Hybrid Kalman occupancy fusion, regime switching, `eval/phase4_ablation.py` |
| **Phase 5** | **78 passed** | Dispatch candidate ranking, incident escalation, responder PWA routes, `sim/dispatch_benchmark.py` |
| **Phase 6** | **83 passed, 0 warnings** | Full security hardening (WS auth, IDOR, SSRF, rate limiting, headers), pairing, multi-cam bench |

---

## 3. Backend Test Results

- **Final Phase 6 `pytest` Run**: **`83 passed`**, **`0` failed**, **`0` warnings** (32.02s observed in consolidated run).
- **Persistence Mode Tested**: All backend unit/integration tests executed against `InMemoryAegisRepository` (`backend/database.py`); live PostgreSQL/PostGIS persistence was **not** tested.

---

## 4. Frontend and PWA Typecheck & Build Results

- **Phase 3**: `dashboard` and `responder-pwa` `tsc --noEmit` and `vite build` passed. Dashboard browser verification passed: **4 zone polygons** and **3 cameras** displayed with **0 browser console or API errors**.
- **Phase 4**: `dashboard` build passed.
- **Phase 5**: `responder-pwa` typecheck and build passed.
- **Phase 6**:
  - Both `dashboard` and `responder-pwa` typechecks (`tsc --noEmit`) and builds (`vite build`) passed.
  - Production dependency audits (`npm audit`) on both `dashboard` and `responder-pwa`: **0 production vulnerabilities**.

---

## 5. Actual YOLOX-Nano Inference Measurements

- **Model**: `models/yolox_nano.onnx` (Apache-2.0)
- **SHA-256**: `C789161ED43C8269FCD4E67C67EEEB4E80C622DA2EB296A20BC6007BD18A0B7D`
- **Execution Provider**: CPU ONNX Runtime (Windows 11, 16 logical CPUs, 15.65 GB RAM).
- Across USB camera and multi-stream CPU benchmarks, actual per-frame YOLOX-Nano inference latency measured **9.63 ms – 11.61 ms (p50)** and **11.89 ms – 14.86 ms (p95)**.

---

## 6. USB Camera Measurements (Phase 2)

Measured on physical USB webcam (`USBCameraAdapter(0)`, `CAP_DSHOW`):

| Configuration | Frames Captured | Frames Processed | Throughput | Latency | CPU / Memory | Drops / Skips |
| :--- | :---: | :---: | :--- | :--- | :--- | :--- |
| **Capture-Only Baseline** | 60 | 60 | **29.98 FPS** | `p50 = 32.53 ms` | — | 0 |
| **USB Camera + YOLOX-Nano + ByteTrack** | 60 | **57** | **28.69 FPS** | `p50 = 11.61 ms`, `p95 = 14.86 ms` | Avg CPU: **70.6%**, Avg RSS: **220.60 MB** | **3** scheduler-skipped, **0** queue drops |

---

## 7. Simulated Multi-Camera Benchmark (Phase 6)

Executed via `eval/phase6_multicam_bench.py` using **simulated camera streams (`SimulatedCameraAdapter`, `is_simulated=True`)** paired with **actual `models/yolox_nano.onnx` CPU inference** (not 9 physical cameras):

| Streams | Per-Stream FPS | Aggregate FPS | Inference `p50` | Inference `p95` | CPU | RSS |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1 stream** | **96.12 FPS/stream** | **96.12 agg FPS** | `10.31 ms` | `11.89 ms` | `72.90%` | `128.52 MB` |
| **4 streams** | **25.30 FPS/stream** | **101.20 agg FPS** | `9.63 ms` | `11.98 ms` | `73.88%` | `128.82 MB` |
| **9 streams** | **10.93 FPS/stream** | **98.36 agg FPS** | `9.85 ms` | `12.60 ms` | `73.39%` | `128.85 MB` |

---

## 8. Occupancy Fusion Ablation Results (`SIMULATED`)

> [!WARNING]
> **SIMULATED (`is_simulated=True`)**: Generated by `eval/phase4_ablation.py` over **900 synthetic steps**. These numbers validate Kalman fusion and regime-switching math only and do **not** represent real-world crowd-counting accuracy.

| Estimator / Metric | Observed Simulated Value |
| :--- | :--- |
| **Tracking-Only RMSE** | `54.3362` |
| **Density-Only RMSE** | `10.6722` |
| **Hybrid RMSE** | `2.0245` |
| **Final Drift** | `1.0010` |
| **95% Confidence Interval Coverage** | `96.11%` |
| **Simulated Adaptive Regime Compute Savings** | `49.5%` |

---

## 9. Congestion-Aware Dispatch Simulation (`SIMULATED`)

> [!WARNING]
> **SIMULATED (`is_simulated=True`)**: Generated by `sim/dispatch_benchmark.py` (`route_source="simulated_osrm_model"`), **120 emergencies**, `seed=42`. Live OSRM routing is **NOT VERIFIED**.

| Dispatch Strategy | Mean Simulated ETA | Comparison |
| :--- | :---: | :--- |
| **Nearest-Distance** | `174.80 s` | Baseline |
| **Congestion-Aware** | `138.14 s` | **20.97% simulated reduction** |

---

## 10. WebSocket Telemetry Latency & Burst Ingest (Phase 6)

- **WebSocket Telemetry E2E (`/ws/dashboard`)**:
  - Sample count: **25**
  - **`p50 = 14.606 ms`**
  - **`p95 = 18.520 ms`**
- **Simulated Camera API Bursts**:
  - **9 simulated camera streams**, **45 requests** total.
  - All 45 requests returned **HTTP 202**.
  - **0 frame files written to disk** (strictly RAM-only processing).

---

## 11. Security Verification

- **Phase 6 Security Hardening**: Verified JWT handshake enforcement on `/ws/dashboard` (`WS_1008_POLICY_VIOLATION`), IDOR ownership checks on responder routes, removal of `osrm_base_url` SSRF vector, `AEGIS_ENV=production` secret/seed guards, in-memory `SlidingWindowRateLimiter` on `/api/v1/auth/login`, `SecurityHeadersMiddleware`, future GPS timestamp rejection (> +30s), and camera reconnect route cleanup.
- **Open Security Items**: 3 Medium findings (`SEC-007`, `SEC-008`, `SEC-009`) remain **OPEN**; see [SECURITY_FINDINGS.md](./SECURITY_FINDINGS.md) for full details.

---

## 12. Limitations

1. **In-Memory Default State**: Backend tests and default runtime use `InMemoryAegisRepository`, in-memory `SlidingWindowRateLimiter`, and in-memory `PairingTokenStore`; state is not shared across workers or persisted across restarts.
2. **Dataset Domain Gap & Licensing**: Per [KNOWN_LIMITATIONS.md](./KNOWN_LIMITATIONS.md), ShanghaiTech and UCF-QNRF are non-commercial only and do not represent oblique-angle, water-glare, or monsoon bathing-ghat conditions.
3. **Simulation vs. Field Reality**: Phase 4 fusion ablation and Phase 5 dispatch benchmarks are synthetic (`is_simulated=True`), and Phase 6 multi-camera scaling used `SimulatedCameraAdapter` rather than 9 physical IP/USB cameras.

---

## 13. Complete `NOT VERIFIED` Register

The following **12 items** were **NOT VERIFIED** in Phases 2–6 and must not be claimed as tested or production-ready:

1. **Live PostgreSQL/PostGIS full CRUD behavior** (Phase 3 and all backend tests ran against `InMemoryAegisRepository`).
2. **Live OSRM routing** (`osrm-backend` / `foot.lua` container integration).
3. **MediaMTX and RTSP live-stream integration** (`mediamtx.exe` / `RTSPCameraAdapter`).
4. **Physical phone camera pairing and LAN HTTPS** (`mkcert` TLS end-to-end smartphone capture).
5. **Physical USB disconnect/reconnect recovery**.
6. **Actual DM-Count checkpoint inference and real-world crowd-count accuracy** (ShanghaiTech / UCF-QNRF MAE & RMSE).
7. **Live Web Push delivery** (`pywebpush` / VAPID to browser/device).
8. **Live Telegram bot delivery** (Telegram Bot API alerts).
9. **PWA browser offline end-to-end verification**.
10. **Real multi-camera physical deployment and CPU scaling** (Phase 6 benchmark used simulated streams).
11. **Real bathing-ghat or venue field accuracy** (glare, low-light, monsoon, dense occlusion).
12. **Ruff and mypy** (unless actually run successfully).
