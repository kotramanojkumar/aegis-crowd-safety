# CrowdGuard AI — Project Progress

## Completed
- **Core Platform:** FastAPI + SQLite/Alembic + React/Vite/TypeScript unified server (`backend/app/main.py`, `frontend/`).
- **Camera Ingestion & Isolation:** USB webcam probing (`DSHOW -> MSMF -> default`), RTSP/HTTP IP Webcam, file/demo replay, and HTTPS/WebSocket phone pairing (`/connect`, `/ws/mobile/{id}/ingest`).
- **Per-Zone Motion & ATZRI:** Isolated Farneback optical flow per polygon (`vision/motion.py`), 7-factor ATZRI baseline with EMA smoothing, hysteresis, reliability `C`, and explainability (`vision/atzri.py`), integrated into `vision/pipeline.py` and `ATZRIPanel.tsx`.
- **Alert Episodes, Incidents & Responders:** Episode grouping in `vision_bridge.py`, incident lifecycle + PDF reports, and no-login `/respond/{token}` links.
- **Research & Prior Art:** `docs/RESOURCE_AUDIT.md`, `docs/PATENT_PRIOR_ART.md`, `vision/experiment_ablations.py`, `vision/benchmark_counting.py`, `vision/benchmark_e2e.py`.

## Next Tasks
- Evaluate on external datasets (CUHK Avenue / MOTChallenge) via offline adapters when downloaded.
- Optional pretrained YOLO fire/smoke weights integration & Leaflet outdoor map tile view.
