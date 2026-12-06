# Stage 14.4 — System Architecture and Methodology

**Date:** 2026-12-06

---

## 1. End-to-End Architecture Overview

CrowdGuard AI separates **production runtime components** (`backend/`, `vision/`, `frontend/`) from **research-only evaluation scripts** (`experiments/stage11/`, `experiments/stage12/`).

```mermaid
flowchart LR
    C["Camera / Mobile Sources (Webcam, USB, HTTP/IP, RTSP, Local, Phone /connect)"] --> W["CameraStreamWorker / MobileIngestWorker (RAM FrameRingBuffer)"]
    W --> S["AdaptiveCameraScheduler (max_concurrent=4, Priority FIFO + 100ms Aging)"]
    S --> D["PersonTracker: YOLOv8n (class 0) + Camera-Scoped ByteTrack"]
    D --> Z["CrowdAnalyticsEngine (Polygon Zones & Tripwires)"]
    W --> M["PerZoneMotionAnalyzer (Farneback Optical Flow, width=240)"]
    E["Open-Meteo Weather & AQI Telemetry"] --> A["ATZRIEngine (7+1 Risk, EMA alpha=0.35, 3-pt Hysteresis)"]
    Z --> A
    M --> A
    A --> DB["SQLite WAL (Aggregate OccupancySnapshot, Alerts, Incidents, RBAC)"]
    A --> WS["Venue-Isolated WebSockets + P1-P4 Alerting"]
    WS --> UI["React 19 Control Room & Token-Based Responder PWA"]
```

---

## 2. Production Component Breakdown

1. **Ingestion & Privacy Buffer (`vision/pipeline.py`, `vision/media_buffer.py`):** `CameraStreamWorker` (`FrameRingBuffer(maxlen=90)`) and `MobileIngestWorker` (`FrameRingBuffer(maxlen=60)`) decode frames strictly in RAM; `stop()` calls `self.ring.clear()`. Optional `blur_faces` blurs upper-body/head regions during on-demand MJPEG encoding (`cv2.imencode`).
2. **Detection & Anonymous Tracking (`vision/pipeline.py:PersonTracker`):** Runs YOLOv8n (`models/person-detector.pt` PyTorch or `.onnx`, `classes=[0]`) + Ultralytics `bytetrack.yaml` per worker. Track IDs are camera-scoped integers never written to disk.
3. **Spatial Zones & Motion (`vision/analytics.py`, `vision/motion.py`):** Point-in-polygon occupancy, `density = occ / area_sqm`, oriented tripwire IN/OUT crossing, and Farneback optical flow (`flow_width=240`) producing `motion_anomaly` and `flow_inconsistency = 1 - r_bar`.
4. **ATZRI `7+1` Engine (`vision/atzri.py`):** Fuses `7` camera factors + `1` non-double-counted environmental term (`0.5x` stale attenuation) with EMA + `3`-point hysteresis.
5. **Bounded Scheduling (`vision/scheduler.py`):** `AdaptiveCameraScheduler` enforces `max_concurrent` via `threading.Condition`, priority-aware FIFO + `100 ms/level` aging, and adaptive stride (`1/2/3`), separating `adaptive_skipped_frames` from `queue_overflow_drops` and `scheduler_timeouts`.
6. **Backend, RBAC & Dispatch (`backend/app/`):** FastAPI + SQLAlchemy 2 (`42` Alembic-managed tables), `9` RBAC roles, venue isolation, P1–P4 alert prioritization, incident playbooks, and one-time-token Responder PWA (`/respond/{token}`).
7. **Research-Only Scripts (`experiments/stage11/`, `experiments/stage12/`):** Isolated ablation adapters, video evaluators, CPU benchmark harnesses, and EMA simulators that import production modules read-only without altering runtime behavior.
