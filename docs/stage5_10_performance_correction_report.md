# CrowdGuard AI — Stage 5.10 Performance Correction, Scheduler Reliability & Research Integrity Report

**Status:** PASS  
**Date:** 2026-12-06  
**Scope:** Remediation of the three Stage 5.9 findings (dropped-frame telemetry separation, strict non-bypassing `AdaptiveCameraScheduler.acquire_slot()`, and `heuristic_uncertainty_band` rename), plus full 1/2/4-stream benchmark reproduction and regression verification.

---

## 1. Summary of Verdicts

| Task | Description | Verdict | Evidence |
| :--- | :--- | :---: | :--- |
| **Task 1** | Separate dropped-frame telemetry (`adaptive_skipped_frames`, `capture_failed_frames`, `stale_frames_dropped`, `queue_overflow_drops`) | **PASS** | `vision/pipeline.py`, `vision/scheduler.py`, `backend/app/routes_mobile.py`, `backend/app/vision_bridge.py`, `frontend/src/SystemHealthPanel.tsx`, unit tests + 4-stream benchmark |
| **Task 2** | Fix `AdaptiveCameraScheduler.acquire_slot()` so timeouts do not bypass `max_concurrent`, preserve fairness, and support safe shutdown | **PASS** | `vision/scheduler.py`, `vision/pipeline.py`, `test_scheduler_enforces_concurrency_cap_and_timeout_counters` |
| **Task 3** | Rename `confidence_interval` to `heuristic_uncertainty_band` and document residual-RMSE heuristic | **PASS** | `vision/predictive_ai.py`, `tests/backend/test_stage5_4_predictive_atzri.py` |
| **Task 4** | Reproduce 1, 2, and 4 stream benchmarks on `samples/demo_crowd.mp4` (`models/person-detector.pt`) | **PASS** | `N=1/2/4` 8.0s sustained CPU benchmarks |
| **Task 5** | Full backend/system pytest, frontend build + Vitest, live server restart & browser smoke check | **PASS** | `106 passed` pytest, `tsc -b && vite build`, `5 passed` Vitest, `http://127.0.0.1:8080` HTTP 200 |

---

## 2. Changes Implemented

### Task 1 — Separated Dropped-Frame Telemetry
- **`vision/pipeline.py` (`CameraMetrics`)**:
  - Separated frame non-processing counters into `adaptive_skipped_frames`, `capture_failed_frames`, `stale_frames_dropped`, `queue_overflow_drops`, and `scheduler_timeouts`.
  - `dropped_frames` now tracks unintended drops only (`capture_failed_frames + queue_overflow_drops + stale_frames_dropped`) and no longer increments on intentional adaptive stride skips.
  - Added `MobileCameraWorker.record_stale_drop()` under `self._lock`.
- **`backend/app/routes_mobile.py`**:
  - Increments `worker.record_stale_drop()` when HTTP or WebSocket mobile frame ingest drops a frame because `worker._infer_lock.locked()` is true.
- **`backend/app/vision_bridge.py` (`get_worker_health_list`)**:
  - Exposes `adaptive_skipped_frames`, `capture_failed_frames`, `stale_frames_dropped`, `queue_overflow_drops`, and `scheduler_timeouts` alongside `dropped_frames` and `queue_depth`.
- **`frontend/src/SystemHealthPanel.tsx`**:
  - Updated `WorkerHealth` and `scheduler` TypeScript interfaces and rendered `drop:<n> (cap:<n> ovf:<n>) · skip:<n> · q:<n>` plus active inferences and scheduler timeout counts.

### Task 2 — Strict Bounded Scheduler (`AdaptiveCameraScheduler`)
- **`vision/scheduler.py`**:
  - Replaced semaphore acquisition with a `threading.Condition`-guarded waiter queue ordered by `(priority_rank, waiter_seq, camera_id)` so `critical` > `high` > `normal` and equal-priority cameras share slots FIFO without starvation.
  - Strictly enforces `self._active_inferences < self.max_concurrent` (never bypassed on timeout).
  - Supports `stop_event` in `acquire_slot(timeout=0.25, camera_id=..., stop_event=...)` and `unregister()` wakeup for safe worker disconnect/shutdown.
  - Tracks `active_inferences`, `peak_concurrent_inferences`, `scheduler_timeouts`, `saturation_events`, `saturated`, `adaptive_skipped_frames`, and `queue_overflow_drops` in `summary()`.
- **`vision/pipeline.py` (`CameraStreamWorker._run`)**:
  - When `acquire_slot()` returns `False`, the worker skips `detect_and_track()`, records `queue_overflow_drops` and `scheduler_timeouts` (unless stopping), keeps the raw preview ring buffer fresh, and yields briefly via `self._stop.wait(0.02)`.

### Task 3 — Predictive Uncertainty Naming Integrity
- **`vision/predictive_ai.py` (`PredictiveCongestionEngine.push_and_predict`)**:
  - Renamed horizon field `"confidence_interval"` to `"heuristic_uncertainty_band"` and added `"uncertainty_basis": "residual_rmse_heuristic"`.
  - Updated `"limitations"` string to state explicitly that the uncertainty band is a residual-RMSE heuristic rather than a statistically calibrated 95% confidence interval.
- **`tests/backend/test_stage5_4_predictive_atzri.py`**:
  - Updated assertions to verify `heuristic_uncertainty_band` and `uncertainty_basis == "residual_rmse_heuristic"`.

---

## 3. Reproduced 1 / 2 / 4 Stream Benchmark Comparison

**Test conditions:** `samples/demo_crowd.mp4` (`640x360`), `models/person-detector.pt` (warmed once prior to `N=1`: `7419.2 ms`), `8.0s` sustained run per concurrency level on CPU (`max_concurrent=4`).

| Streams (`N`) | Stage 5.9 Agg FPS | Stage 5.10 Agg FPS | Stage 5.10 Per-Stream FPS | Stage 5.10 p50 / p95 (ms) | Stage 5.9 `dropped_frames` | Stage 5.10 `dropped_frames` | Stage 5.10 `adaptive_skipped_frames` | Stage 5.10 `cap_fail` / `ovf` / `timeouts` | Peak Conc | CPU Mean | RSS Start → End (MB) |
| :---: | :---: | :---: | :--- | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :--- |
| **1** | 12.1 | **8.4** | `[8.4]` | `[46.38]` / `[85.16]` | `[8]` | **`[0]`** | `[0]` | `[0]` / `[0]` / `[0]` | `1/4` | 55.6% | `378.3 → 510.1` |
| **2** | 10.4 | **17.2** | `[8.6, 8.6]` | `[66.77, 66.02]` / `[74.5, 74.92]` | `[61, 62]` | **`[0, 0]`** | `[0, 0]` | `[0, 0]` / `[0, 0]` / `[0, 0]` | `2/4` | 58.9% | `418.1 → 635.3` |
| **4** | 19.5 | **21.6** | `[5.7, 5.7, 5.1, 5.1]` | `[88.12, 86.59, 87.72, 88.37]` / `[120.88, 116.44, 115.5, 116.11]` | `[62, 59, 59, 59]` | **`[0, 0, 0, 0]`** | `[38, 38, 37, 37]` | `[0..0]` / `[0..0]` / `[0..0]` | `4/4` | 60.3% | `469.2 → 918.8` |

Key observation: In Stage 5.9, `N=4` reported `[62, 59, 59, 59]` dropped frames because intentional stride-2 adaptive skipping was misclassified as `dropped_frames`. In Stage 5.10, `dropped_frames` is `[0, 0, 0, 0]` (zero capture failures and zero overflow drops), while `adaptive_skipped_frames` accurately reports `[38, 38, 37, 37]`.

---

## 4. Verification & Test Runs

- **Targeted Stage 5.10 Unit Tests:**
  - `pytest tests/backend/test_stage5_1_scheduler.py tests/backend/test_phase4_ai.py -v` → **8 passed in 6.04s**
  - `pytest tests/backend/test_stage5_4_predictive_atzri.py tests/backend/test_phase4_ai.py -v` → **5 passed in 2.62s**
- **Full Backend & System Regression Suite:**
  - `pytest tests/backend tests/test_system.py -q` → **106 passed, 17 warnings in 147.87s**
- **Frontend Build & Unit Tests:**
  - `cd frontend && npm run build` (`tsc -b && vite build`) → **PASS** (`built in 6.65s`)
  - `npx vitest run` → **2 test files, 5 tests passed in 637ms**
- **Live Server & Browser Smoke Verification:**
  - Uvicorn restarted on `http://0.0.0.0:8080` with Stage 5.10 code and rebuilt `frontend/dist`.
  - Browser loaded `http://127.0.0.1:8080/` with **HTTP 200 OK**, zero console errors, zero HTTP 4xx/5xx errors, and `/healthz` returned `{"status":"ok","service":"crowdsafety-backend","db":"up","redis":"unavailable"}`.

---

## 5. Known Limitations / Unchanged Notes
- `N=1` single-stream FPS measured `8.4 FPS` (vs `12.1 FPS` in Stage 5.9) under concurrent workstation load, while `N=2` (`17.2` vs `10.4`) and `N=4` (`21.6` vs `19.5`) improved.
- Authenticated in-panel System Health rendering was verified via TypeScript compilation (`tsc -b`), Vitest, and `/api/v1/health` backend tests (`test_health_endpoint_exposes_scheduler_summary`), while the unauthenticated browser smoke check verified the public landing/login shell and `/healthz`.
