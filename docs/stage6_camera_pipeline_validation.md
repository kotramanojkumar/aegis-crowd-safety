# Stage 6.1 — Camera & Video Pipeline Validation Report

**Scope:** Source compatibility, bounded frame lifecycle, and anonymous camera-scoped tracking validation.  
**Environment:** Windows 11, Python 3.14.0, OpenCV 4.14.0, Ultralytics 8.4.185 (`models/person-detector.pt`).

---

## 1. Source Compatibility Matrix

| Source Type | Tested? | Connection & Acquisition Result | FPS / Resolution | Reconnect & Cleanup | Verdict |
| :--- | :---: | :--- | :--- | :--- | :---: |
| **Local Sample Video** (`samples/demo_crowd.mp4`, `crossing_test.mp4`) | Yes | Opens cleanly, loops safely, `get_jpeg()` produces overlays | `8.4–12.3 FPS` (1-cam CPU), `640x360` | `ring` cleared & tracks reset on `stop()` | **PASS** |
| **USB Webcam** (index `0`, `CAP_DSHOW`) | Yes | Opened (`dshow`), read live frame (`frame_read: true`) | `1280x720` (1-frame probe) | Released cleanly via `cap.release()` | **PASS (probe only)** |
| **Mobile Camera Ingest** (`MobileCameraWorker`) | Yes | `push_jpeg()` decoded `640x360` JPEG, `record_stale_drop()` tracked stale drops | `0.2 FPS` (1 push) | `stop()` sets `offline` & clears ring | **PASS** |
| **Invalid / Unreachable RTSP** (`rtsp://127.0.0.1:59999/invalid`) | Yes | Fails safely without crash; sets retry state | `0.0 FPS` | C++ FFmpeg open blocks beyond `2.0s` `stop()` join | **PARTIAL** |
| **Live External RTSP / HTTP-MJPEG Stream** | No | No live external RTSP/MJPEG camera server on LAN | N/A | N/A | **NOT TESTED** |
| **ONVIF Discovery** | Checked | Not implemented in repository | N/A | N/A | **NOT IMPLEMENTED** |

---

## 2. Frame Lifecycle & Anonymous Tracking
- **Bounded Frame Queues:** `FrameRingBuffer(maxlen=60)` prevents unbounded frame accumulation; `stop()` clears ring buffer (`ring_len_after_stop: 0`) and resets `tracks_count=0`, `tracks=[]`, `zones=[]`.
- **Stale Frame Handling:** `MobileCameraWorker` drops frames arriving while `_infer_lock.locked()` via `record_stale_drop()` and resets state after `timeout_sec=10.0` in `check_staleness()`.
- **Anonymous Tracking:** ByteTrack IDs are temporary integers scoped to a single `PersonTracker` instance per camera worker; static audit confirmed zero facial recognition (`face_recognition`, `DeepFace`, `insightface`, `dlib`) and zero cross-camera re-identification.
- **Limitation:** No ground-truth MOT/IDF1/HOTA annotations exist in the repo, so tracking accuracy metrics (IDF1/HOTA/MOTA) are **NOT EVALUATED**.
