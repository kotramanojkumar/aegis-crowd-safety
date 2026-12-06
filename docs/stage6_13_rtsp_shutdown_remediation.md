# Stage 6.13 — Blocker 2: RTSP Worker Shutdown Remediation Report

**Scope:** Bound native OpenCV/FFmpeg open and read blocking on unreachable or slow RTSP/HTTP streams so `CameraStreamWorker.stop()` and `test_source_connection()` terminate cleanly without orphan threads or scheduler slot leaks.  
**Environment:** Windows 11, Python 3.14.0, OpenCV 4.14.0 (`CAP_FFMPEG`).

---

## 1. Root Cause & Fix
- **Root Cause:** `vision/pipeline.py:open_capture()` called `cv2.VideoCapture(source_uri)` with default FFmpeg socket timeouts (~30s+), causing the worker thread to remain blocked inside native C++ `VideoCapture` past `CameraStreamWorker.stop()`'s `2.0s` `thread.join()` timeout.
- **Fix Implemented (`vision/pipeline.py`):**
  1. For `source_type in ("rtsp", "http")` or `rtsp://`/`http://`/`https://` URIs, `open_capture()` now opens with `cv2.CAP_FFMPEG` and `[cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 1500, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 1500]` (configurable via `CS_STREAM_OPEN_TIMEOUT_MS` / `CS_STREAM_READ_TIMEOUT_MS`, with fallback to `cv2.VideoCapture(source_uri)`).
  2. Increased `CameraStreamWorker.stop()` `self._thread.join(timeout=3.0)` so it reliably outlasts the `1500ms` FFmpeg interrupt callback (`_opencv_ffmpeg_interrupt_callback`) if a native open/read just began at stop time.
  3. Combined with Stage 5.11's `self._stop.wait(...)` retry sleeps, disconnect/stop wakes immediately during retry loops and clears scheduler registration and ring buffers.

---

## 2. Verification Results (`tests/backend/test_stage6_13_rtsp_shutdown.py`)

| Test Case | Procedure | Actual Result | Verdict |
| :--- | :--- | :--- | :---: |
| **A. Unreachable RTSP** | Start `CameraStreamWorker` on `rtsp://127.0.0.1:59999/invalid`, wait `0.35s`, call `stop()` | Stopped in `< 3.5s`, `w._thread.is_alive() == False`, `status == "offline"`, `active_inferences` unchanged, unregistered from scheduler | **PASS** |
| **B. Slow / Stalled TCP Stream** | Bind local TCP socket accepting connections without sending bytes; run `test_source_connection` & `CameraStreamWorker.stop()` | `test_source_connection` returned `False` in `< 3.5s`; worker thread terminated (`is_alive() == False`) | **PASS** |
| **C. Repeated Start/Stop** | 2× unreachable RTSP start/stop cycles | Both worker threads terminated cleanly (`is_alive() == False`) | **PASS** |
| **D. Valid Sample Video & USB Probe** | `samples/demo_crowd.mp4` (`models/person-detector.pt`) + `usb_webcam_0` (`CAP_DSHOW`) | Sample video reached `online` with `fps > 0.0`, `ring_len == 0` after stop; USB webcam `0` read `1280x720` frame | **PASS** |
| **E. Live External RTSP Camera** | No external physical RTSP camera server on LAN | N/A | **NOT TESTED** |

---

## 3. Verdict
**PASS (local unreachable/stalled/file/USB verified; live external RTSP camera NOT TESTED)**.
