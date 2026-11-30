# Aegis Crowd Safety — Reproducible Live Demonstration Guide

> [!IMPORTANT]
> **Honesty Rule**: Never present simulated events (`is_simulated=True`) as real emergencies or simulated camera streams as physical cameras. This script uses only verified local components (`InMemoryAegisRepository`, FastAPI, React Dashboard, Responder PWA, `models/yolox_nano.onnx`, and reproducible `eval/`/`sim/` scripts).

---

## Pre-Demo Check (5 Minutes Before Review)

1. Open PowerShell in `E:\One Man`.
2. Confirm `models/yolox_nano.onnx` exists (`3,659,407` bytes):
   ```powershell
   Get-FileHash models\yolox_nano.onnx -Algorithm SHA256
   ```
   Expected: `C789161ED43C8269FCD4E67C67EEEB4E80C622DA2EB296A20BC6007BD18A0B7D`.
3. Ensure dev environment variables are active (default `AEGIS_ENV=development` enables local dev seed users configured via `AEGIS_DEV_*_PASSWORD` or built-in dev defaults in `backend/main.py`).

---

## Step-by-Step Live Demo Script (12 Steps)

### Step 1: Verify Infrastructure Status (Optional Docker / Local Mode)
- **Command**:
  ```powershell
  docker compose -f infra/docker-compose.yml ps
  ```
- **Expected Output**: Lists `postgres`, `valkey`, `osrm` if Docker is running, OR note clearly to the panel that the backend runs cleanly in local `InMemoryAegisRepository` + Haversine fallback mode without requiring external DB/OSRM services.
- **Explain to Faculty**: *"By design, our prototype supports Docker PostgreSQL/PostGIS, Valkey, and OSRM, while falling back cleanly to `InMemoryAegisRepository` and Haversine routing for reproducible local testing."*
- **What Could Go Wrong / Recovery**: Docker Desktop not running → Proceed directly with Step 2 (FastAPI uses `InMemoryAegisRepository` by default).

### Step 2: Start the FastAPI Backend
- **Command** (Terminal 1, from `E:\One Man`):
  ```powershell
  uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
  ```
- **Expected Output**: `Uvicorn running on http://0.0.0.0:8000` and `Application startup complete.`
- **Verify Health**:
  ```powershell
  Invoke-RestMethod http://127.0.0.1:8000/health
  ```
  Expected: `{"status": "ok", "service": "aegis-backend"}`.
- **Explain to Faculty**: *"This starts FastAPI v0.3.0 with `SlidingWindowRateLimiter`, `SecurityHeadersMiddleware`, CORS for ports 5173/5174, 5-role RBAC, and the authenticated `/ws/dashboard` WebSocket hub."*
- **Recovery**: Port 8000 in use → Stop conflicting process or pass `--port 8001` (update frontend API URL if changed).

### Step 3: Start the Operator Dashboard (and Optional Responder PWA)
- **Command** (Terminal 2):
  ```powershell
  cd "E:\One Man\dashboard"
  npm run dev
  ```
  *(Optional Terminal 3 for Responder PWA)*:
  ```powershell
  cd "E:\One Man\responder-pwa"
  npm run dev -- --port 5174
  ```
- **Expected Output**: Vite dev server ready at `http://localhost:5173` (and `5174`).
- **Expected Screen**: Aegis Crowd Safety login screen.
- **Recovery**: Missing `node_modules` → Run `npm install` first.

### Step 4: Log In with Configured Development Role
- **Action**: Open `http://127.0.0.1:5173/` in Chrome/Edge and log in using the configured local `admin` (or `supervisor`) dev credentials from your local environment (`backend/main.py` seeds `admin`, `supervisor`, `security`, `medical`, `volunteer` in non-production mode).
- **Expected Screen**: Header displays `AEGIS CROWD SAFETY`, `WS: CONNECTED` badge, `Sign Out`, and navigation tabs (`Overview`, `Cameras`, `Map`, `Incidents`, `Analytics`).
- **Explain to Faculty**: *"Authentication uses PBKDF2-HMAC-SHA256 password hashing and HS256 JWTs. Notice the `WS: CONNECTED` badge—the WebSocket handshake enforces JWT verification (`SEC-001`)."*
- **Recovery**: `429 Too Many Requests` after >20 failed logins → Wait 60 seconds for the sliding window to reset.

### Step 5: Display Dashboard & Load Simulated Bathing-Ghat Scenario
- **Action**: Click **`Load Bathing-Ghat Scenario (SIMULATED)`** in the top bar.
- **Expected Screen**:
  - `KpiStrip` populates (`CAMERAS 0/3`, `TOTAL OCCUPANCY` with `SIMULATED` badge, `ZONE ALERTS`, `ACTIVE INCIDENTS`, `RESPONDERS`).
  - `VenueMap` displays the **4 seeded zone polygons** and **3 camera markers** zoomed to the venue.
  - `CameraWall` displays the 3 simulated cameras (`Ghat Steps Overhead (Sim)`, `North Entry Funnel (Sim)`, `South Exit Corridor (Sim)`) with `SIMULATED` badges.
- **Explain to Faculty**: *"Every synthetic item is explicitly badged `SIMULATED` so operators never confuse drill/demo data with live hardware."*

### Step 6: Demonstrate Camera Functionality (Verified Source / Simulated Benchmark)
- **Action**: Show `CameraWall` (register/reconnect UI) and, if a USB webcam is attached, run a quick RAM-only check or run the verified `phase6_multicam_bench.py` in Terminal 4:
  ```powershell
  python -m eval.phase6_multicam_bench --streams 1 4 --frames-per-stream 15 --model-path models/yolox_nano.onnx
  ```
- **Expected Output**: Reports real `models/yolox_nano.onnx` CPU inference latency (`~10 ms p50`) on simulated streams (`is_simulated=True`) with zero disk frame writes.
- **Explain to Faculty**: *"This runs actual YOLOX-Nano ONNX Runtime CPU inference. On a physical USB webcam (`USBCameraAdapter(0)`, `CAP_DSHOW`), we measured 28.69 FPS with 11.61 ms p50 inference."*
- **Recovery**: No physical webcam attached → Clearly state that `phase6_multicam_bench.py` uses `SimulatedCameraAdapter` + real ONNX CPU inference.

### Step 7: Explain Person Detection & Tracking
- **Action**: Show `edge/detection/yolox_onnx.py` and `edge/tracking/bytetrack.py` (or reference Slide 10–12).
- **Explain to Faculty**: *"YOLOX-Nano outputs person bounding boxes only (`class_id == 0`, NMS 0.45). ByteTrack performs two-stage IoU association (`>= 0.5`, `>= 0.1`) using ephemeral integer IDs in RAM—zero face recognition or Re-ID. `TripwireCounter` uses bottom-center foot-points and a `_counted_track_ids` set to prevent duplicate counts."*

### Step 8: Demonstrate Occupancy & Density (`eval/phase4_ablation.py`)
- **Command** (Terminal 4):
  ```powershell
  python -m eval.phase4_ablation --seed 42 --format text
  ```
- **Expected Output**: Prints **SIMULATED** 900-step ablation: Tracking-Only RMSE `54.3362`, Density-Only RMSE `10.6722`, **Hybrid RMSE `2.0245`**, 95% CI coverage `96.11%`, simulated compute savings `49.5%`.
- **Explain to Faculty**: *"This simulated ablation shows how 1D Kalman fusion bounds tracking drift while reporting 95% confidence intervals."*

### Step 9: Explain Homography Calibration
- **Action**: Open **`CalibrationModal`** from the Dashboard UI.
- **Expected Screen**: Shows 4-point image ↔ ground-plane calibration modal.
- **Explain to Faculty**: *"Operators map at least 4 non-collinear pixel points to real-world metres. `HomographyCalibrator` enforces collinearity checks and blocks uncalibrated cameras from reporting `persons/m²`."*

### Step 10: Demonstrate Incident Workflows & Congestion-Aware Dispatch
- **Action**: Switch to **`Incidents`** tab in Dashboard (create/acknowledge/assign/resolve a simulated incident) AND run:
  ```powershell
  python -m sim.dispatch_benchmark
  ```
- **Expected Output**: **SIMULATED** 120-emergency benchmark showing Nearest-Distance `174.80 s` vs. Congestion-Aware `138.14 s` (`-20.97%` simulated ETA reduction).
- **Explain to Faculty**: *"Incidents follow the 5-state FSM (`Created -> Notified -> Acknowledged -> Assigned -> Resolved`) with 50 m / 300 s deduplication and 60/180/300 s escalation."*

### Step 11: Demonstrate Responder Management
- **Action**: Open `http://localhost:5174/` (Responder PWA) or show the Responders list/map markers on the Dashboard.
- **Explain to Faculty**: *"Responders explicitly opt in to GPS sharing (`gps_consent`). Withdrawing consent immediately clears `lat`/`lon`, and timestamps older than 120 s or >30 s in the future are rejected."*

### Step 12: Show Evaluation, Security & Test Evidence
- **Command** (Terminal 4):
  ```powershell
  python -m pytest -q
  ```
- **Expected Output**: `83 passed` (`0` failed).
- **Explain to Faculty**: *"We close with transparent engineering discipline: 83/83 tests pass, 8/11 security findings are fixed, 3 Medium findings (`SEC-007`–`009`) remain open, and all 12 unverified external integrations are explicitly disclosed in `docs/EVALUATION.md`."*
