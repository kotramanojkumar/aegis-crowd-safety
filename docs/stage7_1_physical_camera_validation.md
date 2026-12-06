# Stage 7.1 — Physical Camera Validation Report

**Objective:** Validate real physical USB camera acquisition, in-memory YOLOv8n + ByteTrack processing, zone/tripwire/ATZRI wiring, dual-stream coexistence, RTSP failure isolation, and zero-persistence privacy.  
**Environment:** Windows 11, Intel Core i7-1360P (CPU), OpenCV 4.14.0 (`CAP_DSHOW`), `models/person-detector.pt`.  
**Command:** `.\.venv\Scripts\python.exe experiments/stage7/run_stage7_1_physical_camera.py`  
**Result Artifact:** `experiments/stage7/stage7_1_physical_results.json`

---

## 1. Actual Measurements
- **Single Physical USB Webcam (`index 0`, `1280x720`):**
  - `status`: `online`, `fps`: `14.1`, `inference_ms`: `51.5`, `p95_ms`: `60.11`, `dropped_frames`: `0`, `adaptive_skipped_frames`: `0`, `jpeg_bytes_with_blur`: `49,193` (in-memory).
  - Post-`stop()`: `thread_alive_after_stop: false`, `ring_len_after_stop: 0`, `tracks_after_stop: 0`, `status_after_stop: "offline"`.
- **Dual-Stream (`1` Physical USB `1280x720` + `1` Simulated File `demo_crowd.mp4` + `1` Unreachable RTSP `rtsp://127.0.0.1:59999/invalid`):**
  - Physical USB: `13.1 FPS` (`p95: 75.8 ms`, `0` drops, `0` skips).
  - Simulated File: `8.1 FPS` (`p95: 81.5 ms`, `0` drops, `0` skips).
  - Aggregate active FPS: `21.2 FPS`, `peak_concurrent: 2`, `scheduler_timeouts: 0`, `cpu_mean_pct: 58.5%`, `rss: 497.04 -> 823.79 MB`.
  - Unreachable RTSP failed safely (`status: "offline"`) without degrading healthy workers.
- **Privacy Filesystem Check:** `new_files_in_data: []`, `modified_files_in_data: []`.

## 2. Limitations & Reproducibility
- Only **1** physical USB camera was available; multi-camera physical RTSP/LAN pilot is **NOT TESTED**.
- Re-run `experiments/stage7/run_stage7_1_physical_camera.py` using `experiments/stage7/reproducibility_config.json`.
