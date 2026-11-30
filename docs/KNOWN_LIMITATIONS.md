# Known Limitations & Deferred Scope

This document tracks architectural constraints, unverified integrations, dataset restrictions, and postponed features for Aegis Crowd Safety as of Phase 7.

---

## 1. Unverified Integrations (`NOT VERIFIED`)

The following components exist as code, configuration, or design interfaces, but **have not been verified end-to-end against live external services or field hardware**:

| Area | Current State | Verification Gap |
| :--- | :--- | :--- |
| **DM-Count Live `.onnx` Weights** | `edge/density/dm_count_onnx.py` implements the wrapper interface. | No live DM-Count `.onnx` checkpoint was benchmarked; ShanghaiTech / UCF-QNRF MAE and RMSE are **NOT VERIFIED**. |
| **Live PostgreSQL / PostGIS** | Schema/migrations exist under `backend/migrations/`. | Runtime persistence, spatial queries, and failover against a live PostgreSQL + PostGIS instance are **NOT VERIFIED** (Phase 2–6 tests used `InMemoryAegisRepository`). |
| **Live OSRM (`foot.lua`)** | `backend/dispatch/osrm_router.py` implements OSRM integration with fallback. | Live routing queries against a running `osrm-backend` container and OSM extract are **NOT VERIFIED**. |
| **Live RTSP / MediaMTX** | `edge/camera_adapters/rtsp.py` implements RTSP ingest. | Multi-camera live IP stream ingestion through `mediamtx.exe` is **NOT VERIFIED**. |
| **Physical Phone LAN HTTPS** | `backend/pairing.py` + `responder-pwa` support QR pairing and frame upload. | End-to-end smartphone camera capture over `mkcert` LAN HTTPS is **NOT VERIFIED**. |
| **Live Web Push & Telegram** | `backend/notifications/dispatcher.py` implements notification dispatchers. | Live VAPID Web Push delivery (`pywebpush`) and live Telegram Bot API delivery are **NOT VERIFIED**. |
| **Field Bathing-Ghat Accuracy** | Only `USBCameraAdapter(0)` (office webcam) and `is_simulated=True` streams were tested. | Real-world accuracy under bathing-ghat lighting, water glare, monsoon rain, and dense occlusion is **NOT VERIFIED**. |

---

## 2. Dataset Domain Gap & Licensing Restrictions

### 2.1 Domain Gap (Benchmark Datasets vs. Bathing Ghats)
- Standard crowd-counting benchmarks (**ShanghaiTech Part A/B**, **UCF-QNRF**) consist primarily of static internet photographs from urban plazas, stadiums, and street protests.
- **Operational Bathing Ghats** present distinct visual challenges not represented in those datasets:
  - Steep oblique camera angles from elevated poles/towers
  - Specular water glare, wet surfaces, and night/low-light floodlighting
  - Dense umbrellas, barricades, and partial submersion near steps/waterlines
- Consequently, even once DM-Count weights are benchmarked on ShanghaiTech/UCF-QNRF, those MAE/RMSE numbers will **not** directly predict field accuracy at bathing ghats without local validation.

### 2.2 Non-Commercial Dataset Restrictions
- Per [eval/LICENSE_REGISTRY.md](../eval/LICENSE_REGISTRY.md):
  - **ShanghaiTech** (Part A & B) and **UCF-QNRF** are restricted to **non-commercial research and internal evaluation only**.
  - **Prohibited**: Commercial model training on these datasets, or redistribution of datasets/weights trained exclusively on them in a commercial product.
  - Only **YOLOX-Nano** (`models/yolox_nano.onnx`, Apache-2.0) is currently verified with a commercial-friendly license and locally computed SHA-256.

---

## 3. Single-Process In-Memory Architecture Limitations

1. **In-Memory Repository (`backend/database.py`)**:
   - The default runtime uses an in-memory `AegisRepository` implementation. All zones, cameras, incidents, responders, and audit logs are **lost on process restart** until wired to live PostgreSQL/PostGIS.
2. **In-Memory Rate Limiter (`SlidingWindowRateLimiter` in `backend/middleware.py`)**:
   - Sliding-window request counters are stored in local process RAM. Running multiple Uvicorn/Gunicorn workers (`--workers > 1`) splits rate-limit state per worker.
3. **In-Memory Pairing Store (`PairingTokenStore` in `backend/pairing.py`)**:
   - One-use QR pairing tokens and active camera sessions are stored in process RAM (`self._tokens`), which prevents multi-worker sharing and lacks background pruning of expired entries (tracked in `SEC-008`).
4. **Open Security Findings (`SEC-007`, `SEC-008`, `SEC-009`)**:
   - Three Medium-severity findings remain open in [SECURITY_AUDIT.md](./SECURITY_AUDIT.md): PWA `localStorage` JWT storage, `pairing.py` LAN HTTPS/pruning, and full-body buffering prior to `MAX_FRAME_BYTES`.

---

## 4. Postponed / Deferred Features

- **Valkey Pub/Sub Horizontal Scaling**: Multi-node WebSocket fan-out and shared rate-limit/pairing state via Valkey 8 (`BSD-3-Clause`) are deferred.
- **Tauri v2 Native Desktop Packaging**: Bundling `dashboard` into a signed Windows `.exe`/`.msi` via Tauri v2 is deferred; currently served via Vite/browser.
- **Intel OpenVINO Execution Provider Tuning**: `yolox_nano.onnx` was benchmarked on default CPU ONNX Runtime; OpenVINO iGPU/NPU acceleration is deferred.
- **Automated Field Calibration & Multi-Camera Hand-Off**: Homography calibration is operator-assisted per camera; automated cross-camera calibration and multi-camera density stitching remain deferred.
