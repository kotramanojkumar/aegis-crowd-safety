# Edge Node Deployment Guide (Windows Native)

The `/edge` computer vision tier runs **natively on Windows 10/11** (`ADR-002`) for direct `cv2.CAP_DSHOW` USB webcam access and RAM-only frame processing (`0s` disk persistence).

## 1. Camera Modes Supported
- **USB Webcam (`USBCameraAdapter`)**: DirectShow (`CAP_DSHOW`) on Windows with exponential backoff reconnect (`0.5–8.0 s`).
- **Private LAN RTSP (`RTSPCameraAdapter`)**: Pulls private LAN IP camera streams via `mediamtx.exe infra/mediamtx.yml` (`record: no`, `hls: no`). Never expose RTSP ports publicly.
- **Phone Camera (`PhoneCameraAdapter`)**: QR one-use 256-bit token (`POST /api/v1/cameras/pair-qr`), LAN HTTPS (`mkcert`), `640px @ 2 Hz` JPEG, bounded streaming (`MAX_FRAME_BYTES`), consent-gated optional GPS.

## 2. Outbound Hybrid Sync Configuration
In `hybrid` mode, set:
```powershell
$env:AEGIS_DEPLOYMENT_MODE = "hybrid"
$env:AEGIS_EDGE_ID = "edge-ghat-01"
```
Use `PersistentEdgeOutbox("edge/sync/outbox.db", edge_id=$env:AEGIS_EDGE_ID)` and `CloudSyncWorker` to push metadata-only `telemetry.count` and `incident.upsert` events outbound to `https://<cloud-backend>/api/v1/sync/events`.
