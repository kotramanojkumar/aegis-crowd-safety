# CrowdSafety — Project Report Draft & Demo Script

## 1. Introduction & Problem Statement
Large public venues (railway stations, stadiums, festivals, campuses) rely on passive CCTV feeds monitored manually by operators, leading to delayed detection of overcrowding, bottlenecks, and zone intrusions. **CrowdSafety** turns passive video feeds—including RTSP cameras, USB webcams, and paired phone browsers—into an active, privacy-preserving crowd analytics and emergency dispatch platform.

## 2. Literature Gap
Commercial video analytics systems often require proprietary hardware, lack transparent rule explainability, omit handheld ad-hoc camera onboarding, or rely on invasive facial recognition. CrowdSafety addresses this gap with anonymous person tracking, calibrated density (`people/m²`), explainable threshold alerts, and zero-login one-time responder dispatch links.

## 3. Architecture & Methodology
- **Vision (`/vision`):** OpenCV ingestion + Ultralytics YOLO/ByteTrack + ray-casting polygon occupancy, directional tripwire counting, ring-buffer snapshot/clip capture, and rule evaluation.
- **Backend (`/backend`):** FastAPI + SQLAlchemy 2 + Alembic + Argon2/JWT auth + WebSocket `/ws/live` + multi-channel notification adapters + PDF/CSV reporting.
- **Frontend (`/frontend`):** React + Vite + TypeScript + Tailwind control room with Camera Wall, interactive SVG zone/tripwire drawer, Alerts feed, Incident Kanban, Phone `/connect`, Responder `/respond/:token`, Analytics/Heatmap/Evacuation, Dark Mode, and English/Hindi i18n.

## 4. Results, Limitations & Future Scope
- **Measured Results:** `17/17` backend tests passing; `0.0370 ms/frame` analytics+rules overhead; `276.79 ms` mean YOLO+ByteTrack CPU latency (`3.59 FPS` incl. cold start on `samples/demo_crowd.mp4`).
- **Limitations:** CPU-only inference limits concurrent high-FPS streams; handheld phone cameras are marked `situational_view` (no tripwires) due to camera motion; public datasets (CrowdHuman/ShanghaiTech) were not downloaded in this offline workspace.
- **Future Scope:** GPU TensorRT/ONNX acceleration, CSRNet density-map integration for ultra-dense crowds, and Redis multi-worker horizontal scaling.

## 5. 2-Minute Demo Video Script
1. **0:00–0:20:** First-run setup & login on `http://localhost:5173`.
2. **0:20–0:45:** Add `samples/demo_crowd.mp4` on Camera Wall, toggle `Boxes & IDs` and `Face Blur`.
3. **0:45–1:10:** Draw a calibrated zone & tripwire in **Zones & Counting**, watch live occupancy & IN/OUT counts update via `/ws/live`.
4. **1:10–1:35:** Trigger/view an alert in **Rules & Alerts**, convert to an Incident, dispatch a Responder, and open `/respond/<token>` to mark `Reached`.
5. **1:35–2:00:** Show **Analytics** (heatmap, forecast, evacuation exit suggestion, CSV/PDF export) and toggle Dark Mode + Hindi (`हिं`).
