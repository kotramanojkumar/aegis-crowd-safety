# Installation & Setup Guide (Windows 10 / 11)

This guide covers clean-clone installation of **Aegis Crowd Safety** on **Windows 10 / Windows 11** using PowerShell. It is verified against [`docs/WINDOWS_SETUP.md`](./docs/WINDOWS_SETUP.md), [`pyproject.toml`](./pyproject.toml), [`backend/requirements.txt`](./backend/requirements.txt), [`edge/requirements.txt`](./edge/requirements.txt), [`dashboard/package.json`](./dashboard/package.json), [`responder-pwa/package.json`](./responder-pwa/package.json), [`infra/docker-compose.yml`](./infra/docker-compose.yml), and [`infra/.env.example`](./infra/.env.example).

> [!NOTE]
> **Native Windows Edge + Docker Infra (ADR-002)**: PostgreSQL 16 + PostGIS 3.4, Valkey 8, and OSRM run in Docker (`infra/docker-compose.yml`). The Python `/edge` vision pipeline and `mediamtx.exe` run **natively on Windows** for direct `cv2.CAP_DSHOW` USB webcam access without WSL2 `usbipd-win` passthrough.

---

## 1. Prerequisites

Install the following tools on Windows 10/11:

1. **Git for Windows**
2. **Docker Desktop for Windows** (with WSL2 backend enabled)
3. **Python 3.11+** (`requires-python = ">=3.11"` in `pyproject.toml`, including `pip` and `venv`)
4. **Node.js 20+** (with `npm`)
5. **MediaMTX (`mediamtx.exe`)**: Download the Windows binary from official MediaMTX releases (**MIT License**) and place `mediamtx.exe` in your `PATH` or `infra/`.
6. **`mkcert` (optional, BSD-3-Clause)**: Required for LAN HTTPS (`getUserMedia`) phone camera ingest:
   ```powershell
   winget install FiloSottile.mkcert
   ```
7. **Rust Toolchain (optional)**: Only required if building the deferred Tauri v2 desktop shell.

---

## 2. Clone Repository & Verify Model Checkpoint

Clone the repository and verify `models/yolox_nano.onnx` (`Apache-2.0`, `3,659,407` bytes):

```powershell
git clone <YOUR_REPO_URL> "Aegis-Crowd-Safety"
cd "Aegis-Crowd-Safety"

Get-FileHash models\yolox_nano.onnx -Algorithm SHA256
```

**Expected SHA-256** (per [`eval/LICENSE_REGISTRY.md`](./eval/LICENSE_REGISTRY.md)):
```text
C789161ED43C8269FCD4E67C67EEEB4E80C622DA2EB296A20BC6007BD18A0B7D
```

---

## 3. Python Virtual Environment & Dependencies

Create and activate a Python 3.11+ virtual environment from the repository root, then install the editable package and component requirements:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip

# Install editable package + dev tools (fastapi, pydantic, uvicorn, pytest, httpx, ruff, mypy)
pip install -e ".[dev]"

# Component requirement files
pip install -r backend/requirements.txt
pip install -r edge/requirements.txt
```

> [!TIP]
> Running live ONNX/OpenCV edge inference or `eval/phase6_multicam_bench.py` also requires `onnxruntime`, `numpy`, `psutil`, and `opencv-python`.

---

## 4. Frontend Setup (`dashboard` & `responder-pwa`)

### Operator Dashboard (`dashboard/package.json`)
```powershell
cd dashboard
npm install
npm run typecheck
npm run build
cd ..
```

### Responder PWA (`responder-pwa/package.json`)
```powershell
cd responder-pwa
npm install
npm run typecheck
npm run build
cd ..
```

---

## 5. Environment Variables (`infra/.env`)

Copy `infra/.env.example` to `infra/.env` (**never commit `infra/.env` to Git**):

```powershell
Copy-Item infra/.env.example infra/.env
```

Edit `infra/.env` and replace all `CHANGE_ME_*` placeholders (`POSTGRES_PASSWORD`, `DATABASE_URL`, `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`).

### Key `AEGIS_*` Variables (`backend/config.py`)

| Variable | Fallback / Alias | Default | Purpose |
| :--- | :--- | :--- | :--- |
| `AEGIS_ENV` | `ENVIRONMENT` | `development` | `production` rejects default JWT secret and disables dev seed users. |
| `AEGIS_DATABASE_URL` | `DATABASE_URL` | `postgresql://aegis:aegis@localhost:5432/aegis` | PostgreSQL/PostGIS URI. |
| `AEGIS_VALKEY_URL` | `VALKEY_URL` | `redis://localhost:6379/0` | Valkey 8 URI. |
| `AEGIS_JWT_SECRET` | `JWT_SECRET` | `dev-only-insecure-jwt-secret-do-not-use-in-prod` | HS256 signing secret (**override outside dev/test**). |
| `AEGIS_JWT_EXPIRES_SECONDS` | — | `3600` | JWT TTL in seconds (`>= 60`). |
| `AEGIS_GPS_STALE_THRESHOLD_SECONDS` | — | `120` | Responder GPS staleness threshold (`>= 1`). |
| `AEGIS_RATE_LIMIT_ENABLED` | — | `true` | Enable/disable login rate limiter. |
| `AEGIS_RATE_LIMIT_LOGIN_MAX_REQUESTS` | — | `20` | Max `/api/v1/auth/login` requests per window. |
| `AEGIS_RATE_LIMIT_LOGIN_WINDOW_SECONDS` | — | `60` | Login rate-limit window in seconds. |
| `AEGIS_OSRM_URL` | — | `""` | Base URL for OSRM (falls back to Haversine if empty/unreachable). |
| `AEGIS_VAPID_PRIVATE_KEY` / `AEGIS_VAPID_CLAIMS_SUB` | — | `""` | Web Push VAPID credentials (`pywebpush`). |
| `AEGIS_TELEGRAM_BOT_TOKEN` | — | `""` | Telegram Bot API token for alerts. |
| `AEGIS_LAN_IP` / `AEGIS_PORT` | — | Request host / port | Advertised in QR phone pairing URLs. |

---

## 6. Database & Infrastructure Setup (Docker Compose)

`infra/docker-compose.yml` defines three services: `postgres` (`postgis/postgis:16-3.4`), `valkey` (`valkey/valkey:8-alpine`), and `osrm` (`osrm/osrm-backend:latest`).

Before starting `osrm`, pre-process an OSM `.osm.pbf` extract with the pedestrian `foot.lua` profile:

```powershell
New-Item -ItemType Directory -Force -Path infra\osrm-data
# Place region-latest.osm.pbf inside infra\osrm-data\, then run:

docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-extract -p /opt/foot.lua /data/region-latest.osm.pbf
docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-partition /data/region-latest.osrm
docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-customize /data/region-latest.osrm
```

Start the infrastructure stack:

```powershell
docker compose -f infra/docker-compose.yml --env-file infra/.env up -d
docker compose -f infra/docker-compose.yml ps
```

> [!NOTE]
> Live PostgreSQL/PostGIS CRUD and live OSRM routing are `NOT VERIFIED` in Phases 2–6; the backend defaults to `InMemoryAegisRepository` and Haversine fallback when OSRM is unconfigured.

---

## 7. Startup Commands

Run each service in a separate PowerShell terminal:

1. **MediaMTX (Native Windows, `record: no`)**:
   ```powershell
   mediamtx.exe infra/mediamtx.yml
   ```
2. **Backend API (`.venv` activated)**:
   ```powershell
   uvicorn backend.main:app --host 0.0.0.0 --port 8000 --reload
   ```
3. **Operator Dashboard**:
   ```powershell
   cd dashboard
   npm run dev
   ```
   Available at `http://localhost:5173`.
4. **Responder PWA**:
   ```powershell
   cd responder-pwa
   npm run dev -- --port 5174
   ```
   Available at `http://localhost:5174`.

---

## 8. Verification Steps

```powershell
# 1. Backend & Edge unit/integration suite
pytest

# 2. Frontend checks
cd dashboard; npm run typecheck; npm run build; cd ..
cd responder-pwa; npm run typecheck; npm run build; cd ..

# 3. Backend health endpoint
Invoke-RestMethod http://localhost:8000/health
```

Optional static checks (requires `ruff` and `mypy` from `pip install -e ".[dev]"`):
```powershell
ruff check .
ruff format --check .
mypy .
```

---

## 9. Troubleshooting

- **USB Webcam Fails to Open (`CAP_DSHOW`)**:
  - Ensure `/edge` runs natively on Windows (not inside Docker/WSL2).
  - Close Teams, Zoom, OBS, or Windows Camera app holding an exclusive lock.
  - Enable **Windows Settings → Privacy & security → Camera** for desktop apps.
  - Probe indices in RAM: `python -c "import cv2; print([(i, cv2.VideoCapture(i, cv2.CAP_DSHOW).isOpened()) for i in range(4)])"`.
- **Port Conflicts (`8000`, `5173`, `5174`, `5432`, `6379`, `5000`, `8554`, `8889`)**:
  - Check occupied ports with `netstat -ano | findstr :<PORT>` and stop conflicting services or adjust `.env` ports.
- **CORS Errors in Browser**:
  - `backend/main.py` allows `http://localhost:5173` and `http://localhost:5174`. Ensure the Dashboard runs on `5173` and the Responder PWA runs on `5174`.
- **`mkcert` / Phone Camera HTTPS Issues**:
  - Mobile browsers require HTTPS for `getUserMedia`. Run `mkcert -install`, generate certs for `localhost 127.0.0.1 <WINDOWS_LAN_IP>`, install `rootCA.pem` (from `mkcert -CAROOT`) on the phone, and allow inbound TCP ports in Windows Firewall.
