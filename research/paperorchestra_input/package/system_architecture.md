# System Architecture (Frozen)

Production pipeline (`backend/`, `vision/`, `frontend/`):
- **Ingestion:** `CameraStreamWorker` (`FrameRingBuffer(maxlen=90)`) and `MobileIngestWorker` (`FrameRingBuffer(maxlen=60)`), RAM-only.
- **Detection & Tracking:** `PersonTracker` (`models/person-detector.pt` / `.onnx`, `classes=[0]`, `bytetrack.yaml`), camera-scoped integer IDs.
- **Motion & Zones:** `CrowdAnalyticsEngine` (polygon zones, tripwires) + `PerZoneMotionAnalyzer` (Farneback optical flow, `flow_width=240`).
- **Risk Engine:** `ATZRIEngine` (`7+1` fusion, `0.5x` stale attenuation, EMA `alpha=0.35`, `3`-pt hysteresis).
- **Scheduling:** `AdaptiveCameraScheduler(max_concurrent=4)`, priority-aware FIFO + `100 ms/level` aging, stride `1/2/3`.
- **Control Room & Dispatch:** FastAPI + SQLite WAL (`42` Alembic tables), `9` RBAC roles, P1–P4 alerts, one-time-token Responder PWA.

Full Mermaid diagram and module map in [stage14_4_system_architecture_methodology.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage14_4_system_architecture_methodology.md).
