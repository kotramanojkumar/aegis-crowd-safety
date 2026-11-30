# Windows Setup & Environment Reference (Clean Clone)

This guide provides step-by-step instructions for setting up and running **Aegis Crowd Safety** on a clean **Windows 10 / Windows 11** machine using PowerShell.

> **Architecture Note (ADR-002)**: PostgreSQL + PostGIS, Valkey 8, and OSRM run in Docker (`infra/docker-compose.yml`). The `/edge` inference worker and `mediamtx.exe` run **natively on Windows** for direct USB UVC webcam access without WSL2 `usbipd-win` passthrough. Raw frames remain strictly in RAM (`0s` disk persistence).

---

## 1. Prerequisites

Install the following on Windows 10/11:
1. **Git for Windows**
2. **Docker Desktop for Windows** (with WSL2 backend enabled)
3. **Python 3.11+** (`requires-python = ">=3.11"` in `pyproject.toml`, with `pip` and `venv`)
4. **Node.js 20+** (with `npm`)
5. **MediaMTX (`mediamtx.exe`)**: Download the Windows binary from the official MediaMTX releases (**MIT License**) and place `mediamtx.exe` in your `PATH` or `infra/`.
6. **`mkcert`** (**BSD-3-Clause**, optional, required for LAN phone camera HTTPS `getUserMedia` ingest):
   ```powershell
   winget install FiloSottile.mkcert
   ```
7. **Rust Toolchain** (only required if building the optional Tauri v2 desktop shell).

---

## 2. Clone & Configure Environment

```powershell
git clone <YOUR_REPO_URL> "Aegis-Crowd-Safety"
cd "Aegis-Crowd-Safety"

# Copy placeholder environment file (NEVER commit infra/.env)
Copy-Item infra/.env.example infra/.env
```

Edit `infra/.env` and replace all `CHANGE_ME_*` placeholders (such as `POSTGRES_PASSWORD`, `DATABASE_URL`, `VAPID_PUBLIC_KEY`, and `VAPID_PRIVATE_KEY`).

---

## 3. Verify Model Checkpoint (`models/yolox_nano.onnx`)

The YOLOX-Nano ONNX checkpoint (`Apache-2.0`) is tracked at `models/yolox_nano.onnx` (`3,659,407` bytes). Verify its presence and SHA-256 hash in PowerShell:

```powershell
Get-FileHash models\yolox_nano.onnx -Algorithm SHA256
```

Expected SHA-256 (per `eval/LICENSE_REGISTRY.md`):
`C789161ED43C8269FCD4E67C67EEEB4E80C622DA2EB296A20BC6007BD18A0B7D`

---

## 4. Python Virtual Environment & Dependencies

Create and activate a Python 3.11+ virtual environment from the repository root, then install the project and requirements verified against `pyproject.toml`, `backend/requirements.txt`, and `edge/requirements.txt`:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip

# Install editable package + dev tools (fastapi, pydantic, uvicorn, pytest, httpx, ruff, mypy)
pip install -e ".[dev]"

# Or install component requirement files explicitly:
pip install -r backend/requirements.txt
pip install -r edge/requirements.txt
```

> **Note for Live Inference & Benchmarks**: Running `eval.phase6_multicam_bench` or live ONNX/OpenCV edge inference also requires `onnxruntime`, `numpy`, `psutil`, and (for USB/RTSP camera adapters) `opencv-python`.

---

## 5. Prepare OSRM Pedestrian Map Data & Start Docker Infrastructure

OSRM (`osrm/osrm-backend:latest`, **BSD-2-Clause**) requires a pre-processed `.osm.pbf` extract in `infra/osrm-data/` using the pedestrian `foot.lua` profile before starting Compose:

```powershell
New-Item -ItemType Directory -Force -Path infra\osrm-data
# Place your region-latest.osm.pbf inside infra\osrm-data\, then run:

docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-extract -p /opt/foot.lua /data/region-latest.osm.pbf
docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-partition /data/region-latest.osrm
docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-customize /data/region-latest.osrm
```

Start PostgreSQL+PostGIS (`postgis/postgis:16-3.4`), Valkey 8 (`valkey/valkey:8-alpine`), and OSRM:

```powershell
docker compose -f infra/docker-compose.yml --env-file infra/.env up -d
docker compose -f infra/docker-compose.yml ps
```

---

## 6. (Optional) LAN HTTPS Certificates for Phone Camera Ingest

Mobile browsers require HTTPS for `getUserMedia` camera access over LAN:

```powershell
mkcert -install
New-Item -ItemType Directory -Force -Path certs
mkcert -cert-file certs/lan-cert.pem -key-file certs/lan-key.pem localhost 127.0.0.1 <YOUR_WINDOWS_LAN_IP>
```

---

## 7. Running Services Locally

### 7.1 MediaMTX (Native Windows, Recording Disabled)
```powershell
mediamtx.exe infra/mediamtx.yml
```

### 7.2 Backend API (`uvicorn`)
From the repository root (with `.venv` activated):
```powershell
uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
```
Health check: `http://localhost:8000/health`

### 7.3 Operator Dashboard (`dashboard/package.json`)
```powershell
cd dashboard
npm install
npm run dev
```
Runs Vite dev server (default `http://localhost:5173`, allowed by backend CORS).

### 7.4 Responder PWA (`responder-pwa/package.json`)
In a separate terminal:
```powershell
cd responder-pwa
npm install
npm run dev -- --port 5174
```
Runs Vite dev server on `http://localhost:5174` (allowed by backend CORS).

---

## 8. Verification, Test & Benchmark Commands

### 8.1 Automated Tests, Linting & Type Checking
```powershell
# Python tests (pytest)
pytest

# Linting, formatting, and static type checking
ruff check .
ruff format --check .
mypy .

# Frontend TypeScript & production build checks
cd dashboard; npm run typecheck; npm run build; cd ..
cd responder-pwa; npm run typecheck; npm run build; cd ..
```

### 8.2 Reproducible Evaluation & Simulation Harnesses
> **Disclaimer**: `eval.phase4_ablation` and `sim.dispatch_benchmark` produce **SIMULATED** metrics (`is_simulated=True`). `eval.phase6_multicam_bench` runs real ONNX Runtime CPU inference on simulated camera frames. See `docs/EVAL_RESULTS.md`.

```powershell
# Phase 4: Occupancy drift & regime-switching ablations (SIMULATED)
python -m eval.phase4_ablation --seed 42 --format both

# Phase 6: Multi-camera CPU scalability benchmark (1, 4, 9 simulated streams)
python -m eval.phase6_multicam_bench --streams 1 4 9 --frames-per-stream 30 --model-path models/yolox_nano.onnx

# Phase 5: Dispatch policy comparison (SIMULATED OSRM model)
python -m sim.dispatch_benchmark
```

---

## 9. Environment Variable Reference

All variables below are verified against `backend/config.py`, `backend/middleware.py`, `backend/notifications/dispatcher.py`, `backend/dispatch/osrm_router.py`, `backend/pairing.py`, `backend/main.py`, and `infra/.env.example`.

### 9.1 Backend Runtime & Security (`backend/config.py`, `backend/middleware.py`, `backend/main.py`)

| Variable | Fallback / Alias | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `AEGIS_ENV` | `ENVIRONMENT` | `development` | Runtime environment (`production` rejects default JWT secret and disables dev seed users). |
| `AEGIS_DATABASE_URL` | `DATABASE_URL` | `postgresql://aegis:aegis@localhost:5432/aegis` | PostgreSQL/PostGIS connection URI (`infra/.env.example` uses `postgresql+asyncpg://...`). |
| `AEGIS_VALKEY_URL` | `VALKEY_URL` | `redis://localhost:6379/0` | Valkey 8 connection URI. |
| `AEGIS_JWT_SECRET` | `JWT_SECRET` | `dev-only-insecure-jwt-secret-do-not-use-in-prod` | HS256 JWT signing secret (**must be overridden outside dev/test**). |
| `AEGIS_JWT_EXPIRES_SECONDS` | — | `3600` | Access token TTL in seconds (`>= 60`). |
| `AEGIS_GPS_STALE_THRESHOLD_SECONDS` | — | `120` | Max age in seconds before responder GPS coordinates are treated as stale (`>= 1`). |
| `AEGIS_RATE_LIMIT_ENABLED` | — | `true` | Enable/disable `SlidingWindowRateLimiter` (`1/true/yes/on` vs `0/false/no/off`). |
| `AEGIS_RATE_LIMIT_LOGIN_MAX_REQUESTS` | — | `20` | Max `POST /api/v1/auth/login` requests per IP within the window. |
| `AEGIS_RATE_LIMIT_LOGIN_WINDOW_SECONDS` | — | `60` | Sliding window duration in seconds for login rate limiting. |
| `AEGIS_DEV_ADMIN_PASSWORD` | — | `dev-admin-pass` | Dev-only seed password for `admin` user (ignored when `AEGIS_ENV=production`). |
| `AEGIS_DEV_SUPERVISOR_PASSWORD` | — | `dev-supervisor-pass` | Dev-only seed password for `supervisor` user. |
| `AEGIS_DEV_SECURITY_PASSWORD` | — | `dev-security-pass` | Dev-only seed password for `security` user. |
| `AEGIS_DEV_MEDICAL_PASSWORD` | — | `dev-medical-pass` | Dev-only seed password for `medical` user. |
| `AEGIS_DEV_VOLUNTEER_PASSWORD` | — | `dev-volunteer-pass` | Dev-only seed password for `volunteer` user. |

### 9.2 Notifications, Routing & Pairing (`backend/notifications/dispatcher.py`, `backend/dispatch/osrm_router.py`, `backend/pairing.py`)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `AEGIS_VAPID_PRIVATE_KEY` | `""` | VAPID private key for `pywebpush` Web Push delivery (reports `unconfigured` if empty). |
| `AEGIS_VAPID_CLAIMS_SUB` | `""` | VAPID `sub` claim (e.g., `mailto:ops@example.invalid`). |
| `AEGIS_TELEGRAM_BOT_TOKEN` | `""` | Telegram Bot API token for responder inline-keyboard alerts (reports `unconfigured` if empty). |
| `AEGIS_OSRM_URL` | `""` | Base URL for live OSRM server (falls back to Haversine routing if empty/unreachable). |
| `AEGIS_LAN_IP` | Request hostname or `127.0.0.1` | Windows LAN IP advertised in QR/pairing URLs for mobile phone camera ingest. |
| `AEGIS_PORT` | Request port | Backend port advertised in QR/pairing URLs. |

### 9.3 Infrastructure & Edge (`infra/.env.example` & `infra/docker-compose.yml`)

| Variable | Example / Default | Purpose |
| :--- | :--- | :--- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_HOST`, `POSTGRES_PORT` | `aegis` / `CHANGE_ME_LOCAL_DEV_PASSWORD` / `aegis_crowd_safety` / `localhost` / `5432` | Docker PostgreSQL 16 + PostGIS container settings. |
| `VALKEY_HOST`, `VALKEY_PORT`, `VALKEY_PASSWORD` | `localhost` / `6379` / `""` | Docker Valkey 8 container settings. |
| `OSRM_HOST`, `OSRM_PORT`, `OSRM_DATA_DIR`, `OSRM_MAP_FILE` | `localhost` / `5000` / `./osrm-data` / `region-latest.osrm` | Docker OSRM container & `.osrm` map volume settings. |
| `MEDIAMTX_RTSP_PORT`, `MEDIAMTX_WEBRTC_PORT`, `MEDIAMTX_HLS_PORT` | `8554` / `8889` / `8888` | Native `mediamtx.exe` streaming ports. |
| `BACKEND_HOST`, `BACKEND_PORT`, `OSRM_BASE_URL` | `0.0.0.0` / `8000` / `http://localhost:5000` | Backend bind address and OSRM URL reference in `.env.example`. |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | `CHANGE_ME_*` / `mailto:ops@example.invalid` | `.env.example` Web Push placeholders (note: `NotificationDispatcher` reads `AEGIS_VAPID_PRIVATE_KEY` and `AEGIS_VAPID_CLAIMS_SUB`). |
| `EDGE_CAMERA_SOURCE`, `EDGE_TARGET_FPS`, `EDGE_PHONE_MAX_WIDTH`, `EDGE_PHONE_MAX_HZ` | `0` / `8` / `640` / `2` | Edge camera source index/URI, target FPS, and phone ingest caps. |
| `TLS_CERT_PATH`, `TLS_KEY_PATH` | `./certs/lan-cert.pem` / `./certs/lan-key.pem` | `mkcert` LAN HTTPS certificate and key paths. |
