# CrowdSafety QA & Security Report

## Test Suite Summary
- **Backend pytest (`tests/backend`):** **17 passed** (auth, rate limiting, camera CRUD, credential redaction, MJPEG streaming, counting & density, WebSocket `/ws/live`, rules/alerts/escalation, incident lifecycle + PDF, mobile QR pairing + revocation, responder dispatch, analytics/exports, and security checklist).
- **Frontend build (`frontend`):** `tsc -b && vite build` passed cleanly.

## Measured Benchmarks (Windows CPU Host)
- **Counting Benchmark (`vision/benchmark_counting.py`):**
  - `30` deterministic trajectory frames: `0.0643 ms/frame`, `IN=20/20`, `OUT=10/10`, `MAE=0.000`, `RMSE=0.000`.
- **End-to-End Vision Benchmark (`vision/benchmark_e2e.py` on `samples/demo_crowd.mp4`):**
  - `30` frames: `3.59 FPS` overall (CPU), mean YOLO+ByteTrack latency `276.79 ms` (including `7390.18 ms` initial model load), mean analytics+rules latency `0.0370 ms/frame`.

## Severity-Ranked Security & QA Checklist
| Severity | Check | Status | Notes |
|---|---|---|---|
| High | Single-admin Argon2id + JWT + rate limit | Passed | Verified in `test_auth_and_health.py` |
| High | Path traversal blocked on `/api/v1/media/{key}` | Passed | Verified in `test_security_checklist.py` |
| High | Mobile ingest token isolated from admin routes | Passed | Verified in `test_security_checklist.py` |
| Medium | RTSP credentials encrypted & redacted in API | Passed | Verified in `test_cameras_and_vision.py` |
| Medium | File upload extension & size validation | Passed | Verified in `test_cameras_and_vision.py` |
| Low | Redis & Docker Compose on Windows host | Noted | `docker` CLI not installed on this Windows host; backend falls back cleanly to SQLite + in-process workers |
