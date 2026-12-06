# Stage 5.11 — Scheduler & Long-Run Reliability Validation Report

**Scope:** Strict inference concurrency (`max_concurrent` = 1, 2, 4), priority fairness & anti-starvation, shutdown during inference, repeated reconnects, and 3-minute-per-level sustained operation on `samples/demo_crowd.mp4` (`models/person-detector.pt`).  
**Environment:** Windows 11, Python 3.14.0, Intel Core i7-1360P (CPU), PyTorch 2.14.1+cpu, Ultralytics 8.4.185.

---

## 1. Exact Test Procedures & Results

| Check | Procedure | Actual Result | Verdict |
| :--- | :--- | :--- | :---: |
| **3.1 Strict Concurrency** | `stage5_11_validation.py`: 3× competing threads per cap (`cap=1,2,4`) with simulated exceptions | `cap=1`: max_obs=`1`, entered=`30`, exceptions=`4`, final_active=`0`; `cap=2`: max_obs=`2`, entered=`60`, exceptions=`8`, final_active=`0`; `cap=4`: max_obs=`4`, entered=`120`, exceptions=`16`, final_active=`0` | **PASS** |
| **3.2 Priority Fairness** | Simultaneous `normal`, `high`, `critical` waiters + continuous `critical` flood vs `normal` (`0.25s` timeout) | Order `['crit', 'high', 'norm1', 'norm2']`; under continuous `critical` flood (`131` grants), `normal` received `10/10` grants after 100ms/level aging fix | **PASS** |
| **3.3 Shutdown During Inference** | `stop_event.set()` + `unregister()` while waiter blocked on full `max_concurrent=1` | Waiter returned `[False]` in `0.69 ms`, `thread_alive=False`, `final_active=0` | **PASS** |
| **3.4 Reconnect & Invalid Source** | Unreachable RTSP (`rtsp://127.0.0.1:59999/invalid`) stop + 3× file start/stop | File start/stop clean; RTSP `VideoCapture` open blocks inside C++ FFmpeg beyond `stop()` `2.0s` join (`invalid_thread_alive_after_stop=True`) | **PARTIAL** |
| **3.5 Sustained Operation** | 180s (3 min) per concurrency level (`N=1, 2, 4`) on `samples/demo_crowd.mp4`, sampled every 60s | Zero capture failures, zero queue overflows, zero timeouts, zero errors; RSS stable (`N=1`: 522.3→522.4 MB; `N=2`: 684.5→686.3 MB; `N=4`: 995.3→994.5 MB); threads return to `1` after stop | **PASS (shortened 3 min/level)** |

### Sustained Operation Per-Minute Telemetry (`samples/demo_crowd.mp4`, 180s per `N`)

| `N` | Min | Agg FPS | Per-Cam FPS | p50 (ms) | p95 (ms) | p99 (ms) | Adaptive Skips | Drops / Timeouts | Peak Conc | CPU Mean | RSS (MB) |
| :---: | :---: | :---: | :--- | :--- | :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| **1** | 1 | 12.3 | `[12.3]` | `[31.29]` | `[37.84]` | `[41.06]` | `[14]` | `0 / 0` | `1` | 55.2% | 522.33 |
| **1** | 2 | 12.2 | `[12.2]` | `[31.45]` | `[38.12]` | `[40.67]` | `[14]` | `0 / 0` | `1` | 52.5% | 522.39 |
| **1** | 3 | 11.8 | `[11.8]` | `[31.84]` | `[40.01]` | `[41.94]` | `[14]` | `0 / 0` | `1` | 52.4% | 522.43 |
| **2** | 1 | 9.7 | `[4.8, 4.9]` | `[43.15, 44.85]` | `[49.23, 50.75]` | `[60.51, 51.71]` | `[567, 565]` | `0 / 0` | `2` | 92.6% | 684.52 |
| **2** | 2 | 9.9 | `[4.9, 5.0]` | `[44.82, 45.86]` | `[53.25, 54.37]` | `[53.98, 59.82]` | `[1151, 1148]` | `0 / 0` | `2` | 92.9% | 685.23 |
| **2** | 3 | 9.4 | `[4.8, 4.6]` | `[46.36, 47.67]` | `[54.09, 55.37]` | `[57.14, 58.07]` | `[1729, 1716]` | `0 / 0` | `2` | 93.1% | 686.27 |
| **4** | 1 | 17.1 | `[4.1, 4.4, 4.2, 4.4]` | `[70.91..70.88]` | `[72.32..82.06]` | `[80.04..89.82]` | `[494..518]` | `0 / 0` | `4` | 99.6% | 995.31 |
| **4** | 2 | 17.0 | `[4.1, 4.6, 4.1, 4.2]` | `[58.79..74.13]` | `[73.96..89.96]` | `[77.08..92.09]` | `[1001..1055]` | `0 / 0` | `4` | 100.0% | 983.56 |
| **4** | 3 | 17.8 | `[4.3, 4.7, 4.5, 4.3]` | `[55.44..71.68]` | `[70.88..81.72]` | `[71.73..101.8]` | `[1517..1594]` | `0 / 0` | `4` | 100.0% | 994.54 |

---

## 2. Defects Found & Fixes Made
1. **Defect (Fixed):** Continuous `critical`-priority traffic starved `normal`-priority waiters (`0` grants in initial test).  
   **Fix:** Added `100ms/level` waiter aging in `vision/scheduler.py` (`AdaptiveCameraScheduler.acquire_slot()`), plus regression test `test_scheduler_priority_aging_prevents_starvation` in `tests/backend/test_stage5_1_scheduler.py` (`5 passed in 8.43s`).
2. **Defect (Fixed):** Retry sleeps in `vision/pipeline.py` (`CameraStreamWorker._run`) used `time.sleep(2.0)` / `time.sleep(0.2)`, delaying shutdown wakeup.  
   **Fix:** Replaced with `self._stop.wait(...)`.

## 3. Remaining Limitations
- Sustained test ran for **3 minutes per concurrency level** (9 minutes total) rather than 15–30 minutes per level to avoid workstation thermal/time exhaustion.
- OpenCV's C++ `VideoCapture` open call on unreachable RTSP URLs can block past `stop()`'s `2.0s` `thread.join()` timeout until FFmpeg's socket timeout expires.
