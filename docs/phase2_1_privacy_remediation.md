# Phase 2.1 – Privacy Remediation: Zero Persistent Camera Media

## 1. Original Privacy Problem
Prior to Stage 2.1, CrowdGuard AI persisted identifiable camera imagery and video to disk in three active paths:
1. `FrameRingBuffer.snapshot_and_clip` (`vision/media_buffer.py`) wrote `.jpg` snapshots (`cv2.imwrite`) and `.mp4` clips (`cv2.VideoWriter`) to `data/media/snapshots/` and `data/media/clips/` whenever `CameraStreamWorker`, `MobileCameraWorker`, or manual overcrowding escalation triggered an alert.
2. `POST /api/v1/cameras/upload` (`backend/app/routes_cameras.py`) accepted up to 3 GB photo/video uploads and persisted them to `data/media/uploads/`.
3. `infra/scripts/retention.py` only deleted legacy `snapshots/` and `clips/` when manually invoked, leaving `uploads/` uncleaned indefinitely.

## 2. Affected Source Files
- `vision/media_buffer.py`
- `vision/pipeline.py`
- `backend/app/vision_bridge.py`
- `backend/app/routes_alerts.py`
- `backend/app/routes_cameras.py`
- `frontend/src/CameraWall.tsx`
- `infra/scripts/retention.py`
- `tests/backend/test_privacy_zero_media.py` (new)
- `tests/backend/test_rules_and_alerts.py`
- `tests/backend/test_atzri_and_motion.py`
- `tests/backend/test_cameras_and_vision.py`

## 3. Old Media Data Flow
`Camera frame` -> `FrameRingBuffer.push()` -> `Alert trigger` -> `FrameRingBuffer.snapshot_and_clip()` -> `cv2.imwrite` / `cv2.VideoWriter` to `data/media/snapshots/` & `clips/` -> `Alert.snapshot_key` / `Alert.clip_key` stored in SQLite -> served via `GET /api/v1/media/{key}`.  
`User upload` -> `POST /api/v1/cameras/upload` -> `data/media/uploads/<uuid><ext>` written via `open(..., "wb")`.

## 4. New Privacy-Preserving Data Flow
`Camera frame` -> `FrameRingBuffer.push()` (bounded in-memory `deque`, cleared on `stop()`) + in-memory YOLO/ByteTrack + zone/ATZRI analytics -> live MJPEG via `cv2.imencode(".jpg", ...)` in memory only -> `Alert` created with structured metadata only (`snapshot_key=""`, `clip_key=""`).  
`POST /api/v1/cameras/upload` -> rejected immediately with **HTTP 410 Gone**; no directories or files created.  
`GET /api/v1/media/{key}` -> blocks `snapshots/`, `clips/`, and `uploads/` prefixes with **HTTP 410 Gone**, while preserving `floorplans/` and `attachments/`.

## 5. Removed Persistence Behavior
- Removed `cv2.imwrite`, `cv2.VideoWriter`, and directory creation from `FrameRingBuffer.snapshot_and_clip` (`vision/media_buffer.py`), converting it to an enforced `("", "")` no-op and adding `clear()` + `__len__()`.
- Removed `snapshot_and_clip` calls from `CameraStreamWorker._run` and `MobileCameraWorker.push_jpeg` (`vision/pipeline.py`), and added buffer release (`self.ring.clear()`, `self._raw_frame = None`) on `stop()`.
- Enforced `snapshot_key=""` and `clip_key=""` in `_on_vision_alert` (`backend/app/vision_bridge.py`) and `trigger_overcrowding_alert` (`backend/app/routes_alerts.py`).

## 6. Disabled Upload Behavior
- `POST /api/v1/cameras/upload` (`backend/app/routes_cameras.py`) now returns **HTTP 410 Gone** without reading or writing uploaded bytes or creating `data/media/uploads/`.
- `frontend/src/CameraWall.tsx` removed the Upload Video / Upload Photo buttons and `handleUpload` handler, replacing them with a `Zero-Persistence Privacy Mode: live streams only (media uploads disabled)` indicator and renaming the file option to `Local Sample Video`.

## 7. Preserved Functionality
- Live MJPEG streaming (`cv2.imencode` in memory only), YOLO detection, ByteTrack anonymous session tracking, zone counting, flow analytics, ATZRI, predictive AI, alerts, incident management, playbooks, responder dispatch, PWA, auth/RBAC, floor plans (`floorplans/`), and `.txt`/`.pdf` incident attachments (`attachments/`).

## 8. Test Cases & 9. Test Results
- `tests/backend/test_privacy_zero_media.py` (9 test functions covering all 15 mandatory privacy requirements): **9 passed**.
- Full backend suite (`pytest tests/backend -v`): **69 passed, 0 failed** (104.92s).
- Frontend build (`cd frontend && npm run build`: `tsc -b && vite build`): **passed** (`dist/assets/index-CJ9tHgjk.js` 657.88 kB, built in 8.44s).

## 10. Remaining Limitations
- Legacy sample/test media files already on disk in `data/media/` were intentionally not deleted without user approval.
- Browser UI QA and physical webcam/RTSP hardware tests were not executed as part of this code-and-test pass.
- Note: `app/server.py` and `app/vision.py` (legacy Phase 0/prototype files) still contain `cv2.imencode` / `io.BytesIO` in-memory operations; they are not active in the FastAPI `backend.app.main` production path.

## 11. Existing Media Directories Requiring User-Approved Cleanup
Observed on disk in `c:\Users\manoj\Desktop\HACKATHON\data\media`:
- `clips/`: 2 files, 2,334,711 bytes (prohibited camera media — legacy)
- `snapshots/`: 2 files, 195,373 bytes (prohibited camera media — legacy)
- `uploads/`: 2 files, 30,761,890 bytes (prohibited camera media — legacy, not covered by `infra/scripts/retention.py`)

**Recommended user-approved cleanup procedure:** After user confirmation, manually remove `data/media/clips/`, `data/media/snapshots/`, and `data/media/uploads/` (e.g., `Remove-Item -Recurse -Force data\media\clips, data\media\snapshots, data\media\uploads`) while leaving `floorplans/` and `attachments/` intact.
