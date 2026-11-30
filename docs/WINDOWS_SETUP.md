# Windows Setup Guide (Clean Clone)

This guide covers setting up **Aegis Crowd Safety** on a clean Windows 10/11 machine.

> **Architecture Note**: PostgreSQL+PostGIS, Valkey 8, and OSRM run in Docker (`infra/docker-compose.yml`). The `/edge` inference service and `mediamtx.exe` run **natively on Windows** for direct USB webcam access (see [docs/DECISIONS.md](./DECISIONS.md) ADR-002).

---

## 1. Prerequisites

Install the following tools on Windows:
1. **Git for Windows**
2. **Docker Desktop for Windows** (WSL2 backend enabled)
3. **Python 3.11+** (with `pip` and `venv`)
4. **Node.js 20+** (with `npm`)
5. **MediaMTX (`mediamtx.exe`)**: Download the Windows binary from the official MediaMTX releases (MIT License) and place `mediamtx.exe` in your PATH or `infra/`.
6. **`mkcert`** (BSD-3-Clause, optional for LAN phone camera HTTPS ingest):
   ```powershell
   winget install FiloSottile.mkcert
   ```
7. **Rust Toolchain** (only needed if building the Tauri v2 desktop shell).

---

## 2. Clone & Configure Environment

```powershell
git clone <YOUR_REPO_URL> "Aegis-Crowd-Safety"
cd "Aegis-Crowd-Safety"

# Copy placeholder environment file (do NOT commit infra/.env)
Copy-Item infra/.env.example infra/.env
```

Edit `infra/.env` and replace `CHANGE_ME_*` placeholders (such as `POSTGRES_PASSWORD`, `DATABASE_URL`, and `VAPID_*` keys).

---

## 3. Prepare OSRM Pedestrian Map Data (`foot.lua`)

OSRM requires a pre-processed `.osm.pbf` extract in `infra/osrm-data/` before starting Docker Compose:

```powershell
New-Item -ItemType Directory -Force -Path infra/osrm-data
# Place your region-latest.osm.pbf inside infra/osrm-data/, then run:

docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-extract -p /opt/foot.lua /data/region-latest.osm.pbf
docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-partition /data/region-latest.osrm
docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-customize /data/region-latest.osrm
```

---

## 4. Start Infrastructure Services (Docker)

```powershell
docker compose -f infra/docker-compose.yml --env-file infra/.env up -d
```

Verify containers are healthy:
```powershell
docker compose -f infra/docker-compose.yml ps
```

---

## 5. (Optional) Generate LAN HTTPS Certificates for Phone Ingest

Mobile browsers require HTTPS for `getUserMedia` camera access on LAN:

```powershell
mkcert -install
New-Item -ItemType Directory -Force -Path certs
mkcert -cert-file certs/lan-cert.pem -key-file certs/lan-key.pem localhost 127.0.0.1 <YOUR_WINDOWS_LAN_IP>
```

---

## 6. Python Environment Setup

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install ruff mypy pytest
# Install backend/edge requirements once available:
# pip install -r backend/requirements.txt
# pip install -r edge/requirements.txt
```

---

## 7. Native Windows Media & Edge Services

Run MediaMTX natively (recording disabled via `infra/mediamtx.yml`):
```powershell
mediamtx.exe infra/mediamtx.yml
```

Once `/backend`, `/edge`, and `/frontend` modules are present:
- Start `/backend` API server (uvicorn / FastAPI)
- Start `/edge` native Windows webcam/phone inference worker
- Start `/frontend` dev server (`npm install && npm run dev` inside `frontend/`)

---

## 8. Verification Commands

Run quality checks from the repository root:

```powershell
ruff check .
ruff format --check .
mypy .
pytest
```

For frontend TypeScript verification (`dashboard/` and `responder-pwa/`):
```powershell
cd dashboard; npx tsc --noEmit; cd ..
cd responder-pwa; npx tsc --noEmit; cd ..
```
