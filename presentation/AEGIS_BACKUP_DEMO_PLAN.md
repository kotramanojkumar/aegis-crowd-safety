# Aegis Crowd Safety — Demonstration Backup Plan

Use this contingency matrix if any hardware, network, or external service fails during the live VIT review. **Never pretend a fallback or simulated run is a live external integration.**

---

## Contingency Matrix

| Failure Scenario | What Fails | Immediate Local Backup Action | What to Explain vs. Describe Only |
| :--- | :--- | :--- | :--- |
| **1. Internet Unavailable** | External OpenStreetMap tiles on Leaflet `VenueMap`; Telegram/Web Push | Backend, Dashboard (`localhost:5173`), PWA (`localhost:5174`), `pytest`, and `eval/`/`sim/` all run **100% offline**. Zone polygons & camera markers still render over Leaflet grid. | **Demonstrate**: API, KPIs, Incidents, `pytest`, `eval/`, `sim/`. **Describe**: Map base tiles require internet/cached tiles. |
| **2. PostgreSQL / Docker Unavailable** | `aegis-postgres`, `aegis-valkey`, `aegis-osrm` containers down | FastAPI (`uvicorn backend.main:app`) automatically runs on `InMemoryAegisRepository` (`backend/database.py`). | **Demonstrate**: Full REST API, WebSocket, and Dashboard workflows. **Describe**: `001_initial_schema.sql` PostGIS schema (explicitly `NOT VERIFIED` live). |
| **3. Physical USB Camera Unavailable** | `USBCameraAdapter(0)` missing or locked by Zoom/Teams | Run `python -m eval.phase6_multicam_bench --streams 1 4 --frames-per-stream 15 --model-path models/yolox_nano.onnx` + Dashboard `Load Bathing-Ghat Scenario (SIMULATED)`. | **Demonstrate**: Real YOLOX-Nano ONNX CPU inference on simulated frames. **Describe**: Phase 2 physical USB webcam `28.69 FPS` benchmark (`docs/EVALUATION.md`). |
| **4. RTSP / MediaMTX Fails** | `mediamtx.exe` or IP camera unreachable | Use `SimulatedCameraAdapter` / Dashboard scenario. | **Describe Only**: `RTSPCameraAdapter` + `infra/mediamtx.yml` (`record: no`), explicitly noting live RTSP is `NOT VERIFIED`. |
| **5. Phone Pairing Fails** | Mobile Wi-Fi isolation or `mkcert` CA untrusted on phone | Show `backend/pairing.py` code (`PairingTokenStore`, SHA-256 token hashing, 640px @ 2 Hz cap) and Phase 2/6 pairing tests in `pytest`. | **Describe Only**: QR pairing flow and `SEC-008` open LAN HTTPS limitation (`NOT VERIFIED` physically). |
| **6. Web Push / Telegram Unavailable** | No VAPID keys, no Telegram token, or offline | Show `NotificationDispatcher` (`backend/notifications/dispatcher.py`) returning honest `unconfigured` status rather than silent success. | **Describe Only**: `pywebpush` & Telegram inline-keyboard payload design (`NOT VERIFIED` live). |
| **7. OSRM Routing Unavailable** | `aegis-osrm` container not running | `CongestionAwareDispatcher` automatically falls back to `HaversineRouteEstimator` (`1.3 m/s`), and `python -m sim.dispatch_benchmark` runs offline. | **Demonstrate**: Live Haversine fallback dispatch + simulated 120-emergency benchmark (`-20.97%` simulated ETA). **Describe**: OSRM `foot.lua` (`NOT VERIFIED` live). |

---

## Emergency "Zero-Server" Fallback (If Laptop Cannot Run Servers)

If Python/Node servers fail to start during the review:
1. Open `presentation/AEGIS_FINAL_PRESENTATION.pptx` (includes actual Phase 3/4 Dashboard screenshot on Slide 18 and all charts).
2. Run `python -m pytest -q` (`83 passed`) in a terminal to prove live test integrity.
3. Walk through `docs/ARCHITECTURE.md`, `docs/EVALUATION.md`, and `docs/SECURITY_FINDINGS.md` directly in the IDE.
