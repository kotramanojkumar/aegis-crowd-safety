# Production / Cloud Deployment Guide (Mode A)

> [!IMPORTANT]
> **Status**: **CONFIGURED BUT NOT DEPLOYED / BLOCKED BY ACCOUNT ACCESS**. No cloud provider accounts (Render, Neon, Cloudflare Pages, Upstash) are connected in this environment, and no paid tiers have been activated.

---

## 1. Selected Free-Tier Cloud Architecture

Per [DEPLOYMENT_PROVIDER_COMPARISON.md](./DEPLOYMENT_PROVIDER_COMPARISON.md):
- **FastAPI Backend + WebSockets**: Render Free Web Service (`uvicorn backend.main:app --host 0.0.0.0 --port $PORT`)
- **Database**: Neon Free PostgreSQL + PostGIS (`CREATE EXTENSION IF NOT EXISTS postgis;`)
- **Operator Dashboard & Responder PWA**: Cloudflare Pages (`npm run build` -> `dist/`)
- **Distributed Rate Limiter (Optional)**: Upstash Redis TLS (`AEGIS_VALKEY_URL`)

---

## 2. Backend Deployment Steps (Render + Neon)

1. Provision a Neon PostgreSQL project and enable PostGIS (`CREATE EXTENSION IF NOT EXISTS postgis;`).
2. Apply `backend/migrations/001_initial_schema.sql` against the Neon DSN. *(Note: `PostgresPostGISRepository` in `backend/database.py` currently implements `list_zones` and `append_audit_log` only; full 25-method Postgres CRUD parity must be completed before relying on Postgres for full live incident/camera persistence.)*
3. Create a Render Web Service pointing to this repository:
   - **Build Command**: `pip install -r backend/requirements.txt`
   - **Start Command**: `uvicorn backend.main:app --host 0.0.0.0 --port $PORT --proxy-headers`
   - **Health Check Path**: `/health`
4. Set all environment variables from [`.env.production.example`](../.env.production.example) in Render's secret manager (`AEGIS_ENV=production`, strong `AEGIS_JWT_SECRET`, explicit `AEGIS_CORS_ORIGINS`, `AEGIS_ENABLE_API_DOCS=false`).

---

## 3. Frontend Deployment Steps (Cloudflare Pages)

### Operator Dashboard (`dashboard/`)
- **Build Command**: `npm ci && npm run build`
- **Output Directory**: `dist`
- **Build Env Vars**:
  - `VITE_API_BASE_URL=https://<your-render-backend>.onrender.com`
  - `VITE_WS_URL=wss://<your-render-backend>.onrender.com/ws/dashboard`

### Responder PWA (`responder-pwa/`)
- **Build Command**: `npm ci && npm run build`
- **Output Directory**: `dist`
- **Build Env Vars**:
  - `VITE_API_BASE_URL=https://<your-render-backend>.onrender.com`
- Ensure `dist/` contains no `localhost` API references before publishing.
