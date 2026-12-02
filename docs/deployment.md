# CrowdSafety Deployment Guide

## Option A: Docker Compose (Linux / Production-like Host)
1. Generate secrets:
   - `CS_JWT_SECRET` (32+ random bytes)
   - `CS_ENCRYPTION_KEY` (`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`)
   - `POSTGRES_PASSWORD`
2. Place TLS certificates in `certs/aegis.pem` and `certs/aegis-key.pem` (for HTTPS Nginx termination).
3. Place YOLO weights at `models/person-detector.pt`.
4. Start the stack:
   ```bash
   docker compose -f infra/docker-compose.yml up --build -d
   ```
5. Verify health: `curl -k https://localhost/healthz`

## Option B: Windows Local Development Runner
1. Activate `.venv` and install backend deps:
   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
   ```
2. Run Alembic migrations:
   ```powershell
   .\.venv\Scripts\python.exe -m alembic -c backend\alembic.ini upgrade head
   ```
3. Start FastAPI backend:
   ```powershell
   $env:PYTHONPATH = '.'
   .\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
   ```
4. Start React frontend:
   ```powershell
   cd frontend
   npm install
   npm run dev
   ```
5. Backup & Retention:
   - Backup SQLite DB: `.\infra\scripts\backup.ps1`
   - Run media retention cleanup: `.\.venv\Scripts\python.exe infra\scripts\retention.py`
