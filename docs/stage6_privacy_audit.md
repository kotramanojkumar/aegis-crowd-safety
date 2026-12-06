# Stage 6.2 — Privacy & Data-Persistence Audit Report

**Scope:** Static source audit, runtime filesystem audit during active video processing, API privacy checks, and database schema privacy inspection.  
**Environment:** Windows 11, CrowdGuard AI repository (`backend/`, `vision/`, SQLite).

---

## 1. Privacy Verification Matrix

| Requirement | Static Inspection | Runtime Test | Database Inspection | Result | Evidence | Remaining Limitations |
| :--- | :--- | :--- | :--- | :---: | :--- | :--- |
| **No facial recognition / biometrics** | Recursive grep across `backend/` & `vision/` found `0` matches for `face_recognition`, `DeepFace`, `mediapipe`, `insightface`, `dlib` | `get_jpeg(blur_faces=True)` optional blur verified in-memory | No biometric columns in `models.py` | **PASS** | Static grep + `stage6_camera_privacy_validation.py` | External camera firmware / OS-level screen recording is outside app control |
| **No persistent camera video, frames, snapshots, or clips** | `0` `cv2.imwrite` or disk `VideoWriter` calls in `backend/` & `vision/` (`imencode` is in-memory only) | Before/after `data/` tree diff during `CameraStreamWorker` + alert callback: `new_files=[]`, `modified=[]` | `test_privacy_zero_media.py` & `OccupancySnapshot` store aggregates only | **PASS** | `stage6_camera_privacy_validation.py` + `pytest` | Legacy `snapshot_key`/`clip_key` columns exist in schema for compatibility and remain empty (`""`) |
| **Camera-scoped anonymous tracking only** | ByteTrack per-worker `PersonTracker` | Tracks reset on `stop()` (`tracks_after_stop: 0`) | No person-level track IDs or trajectories stored in DB | **PASS** | `vision/pipeline.py` + `models.py` | Single-camera occlusion can still assign a new anonymous track ID on re-entry |
| **Deprecated media endpoints reject uploads/retrieval** | Verified in `backend/app/routes_cameras.py` & `routes_alerts.py` | Covered by `tests/backend/test_privacy_zero_media.py` | No media blobs persisted | **PASS** | `pytest tests/backend` (`106 passed`) | N/A |

---

## 2. Scope Boundary
Application-level persistence and biometric exclusions are verified **PASS** within CrowdGuard AI's Python/FastAPI/Vision codebase. Universal privacy guarantees additionally depend on host OS security, TLS termination, and external camera network isolation.
