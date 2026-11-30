# Deployment & Operations Guide

> [!CAUTION]
> **Capstone Prototype — NOT Production-Ready**: Aegis Crowd Safety is a B.Tech capstone prototype. **Do not deploy it to live public venues or production environments** until all 12 `NOT VERIFIED` integrations are validated, the 3 open Medium security findings (`SEC-007`, `SEC-008`, `SEC-009`) are remediated, and in-memory state stores (`InMemoryAegisRepository`, `SlidingWindowRateLimiter`, `PairingTokenStore`) are replaced with distributed PostgreSQL/Valkey implementations.

---

## 1. Local Deployment Architecture

Per ADR-002 ([`docs/DECISIONS.md`](./docs/DECISIONS.md)), Aegis uses a hybrid Windows-native + Docker Compose topology:

- **Native Windows Host**: Python `/edge` vision pipeline, FastAPI `/backend` (or containerizable once wired to live DB), and `mediamtx.exe` (`infra/mediamtx.yml` with `record: no`, `hls: no`).
- **Docker Compose (`infra/docker-compose.yml`)**: `postgres` (`postgis/postgis:16-3.4`, port `5432`), `valkey` (`valkey/valkey:8-alpine`, port `6379`), and `osrm` (`osrm/osrm-backend:latest`, port `5000`).

Start the infrastructure containers:
```powershell
docker compose -f infra/docker-compose.yml --env-file infra/.env up -d
```

---

## 2. Environment Configuration

Copy `infra/.env.example` to `infra/.env` (**never commit `infra/.env`**) and configure `backend/config.py` settings:

- **`AEGIS_ENV=production`**:
  - Rejects `DEV_ONLY_JWT_SECRET_FALLBACK` at startup (`Settings._reject_dev_secret_in_production`).
  - Disables dev seed users (`admin`, `supervisor`, `security`, `medical`, `volunteer`) in `backend/main.py`.
- **`AEGIS_JWT_SECRET`**: Generate a 256-bit secret:
  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```
- **`AEGIS_OSRM_URL`**, **`AEGIS_VAPID_PRIVATE_KEY`**, **`AEGIS_VAPID_CLAIMS_SUB`**, **`AEGIS_TELEGRAM_BOT_TOKEN`**: Configure external routing/notification endpoints if testing those integrations.

---

## 3. Database Migration (`001_initial_schema.sql`)

The PostgreSQL 16 + PostGIS 3.4 schema is defined in [`backend/migrations/001_initial_schema.sql`](./backend/migrations/001_initial_schema.sql) (9 tables: `zones` with GIST index, `cameras`, `camera_sources`, `counts`, `incidents`, `responders`, `responder_availability`, `notification_state`, and append-only `audit_logs` with `BEFORE UPDATE OR DELETE` trigger).

> [!WARNING]
> **Live PostgreSQL Runtime `NOT VERIFIED`**: All Phase 2–6 tests and the default backend runtime use `InMemoryAegisRepository` (`backend/database.py`), meaning state is lost on process restart. Live `PostgresPostGISRepository` CRUD and migrations have not been verified end-to-end.

---

## 4. Backup & Recovery

Full step-by-step PowerShell commands are documented in [`docs/OPERATIONS_AND_RECOVERY.md`](./docs/OPERATIONS_AND_RECOVERY.md):

- **PostgreSQL + PostGIS**: Logical backup via `docker exec -t aegis-postgres pg_dump -U aegis -d aegis_crowd_safety -Fc` and restore via `pg_restore` after `CREATE EXTENSION IF NOT EXISTS postgis;`.
- **Valkey 8**: Trigger `valkey-cli BGSAVE`, poll `LASTSAVE`, and archive `/data/dump.rdb`.
- **OSRM (`foot.lua`)**: Stop `osrm`, re-run `osrm-extract`, `osrm-partition`, and `osrm-customize` on `region-latest.osm.pbf`, and restart `osrm`.

---

## 5. Pre-Production Security Checklist

Before any multi-worker or non-demo deployment, resolve all open items from [`docs/SECURITY_FINDINGS.md`](./docs/SECURITY_FINDINGS.md):

- [ ] **Remediate `SEC-007` (Open, Medium)**: Migrate Responder PWA JWT from `window.localStorage` (`responder-pwa/src/api/client.ts`) to `HttpOnly; Secure; SameSite=Strict` cookies or a BFF session.
- [ ] **Remediate `SEC-008` (Open, Medium)**: Enforce reverse-proxy / `mkcert` TLS termination for phone pairing and add background TTL pruning to `PairingTokenStore._tokens` and `_sessions` (`backend/pairing.py`).
- [ ] **Remediate `SEC-009` (Open, Medium)**: Stream request bodies in `backend/pairing.py` (`request.stream()`) to enforce `MAX_FRAME_BYTES` (10 MiB) incrementally before buffering in RAM, and enforce `client_max_body_size` at the reverse proxy.
- [ ] **Replace In-Memory Rate Limiter (`SEC-005`)**: Replace `_SlidingWindowStore` (`backend/middleware.py`) with a **Valkey-backed** distributed rate limiter before running `uvicorn --workers > 1`.
- [ ] **Verify Secret & Seed Guards (`SEC-004`)**: Confirm `AEGIS_ENV=production` and a non-default `AEGIS_JWT_SECRET`.

---

## 6. Monitoring & Privacy Verification

- **Backend Health**: `GET http://localhost:8000/health`
- **WebSocket Stream**: `ws://localhost:8000/ws/dashboard?token=<JWT>` (rejects unauthenticated handshakes with `WS_1008_POLICY_VIOLATION`).
- **MediaMTX `record: no` Check** (zero-disk-persistence invariant):
  ```powershell
  Select-String -Path infra/mediamtx.yml -Pattern "record:|hls:"
  Get-ChildItem -Recurse -Include *.mp4,*.ts,*.m3u8,*.fmp4 -ErrorAction SilentlyContinue
  ```
  Expected: `hls: no`, `record: no`, and **zero** media files on disk.

---

## 7. Operational Troubleshooting

- **OSRM Unavailable**: `OSRMClient` automatically falls back to `HaversineRouteEstimator` (`1.3 m/s` walking speed) when OSRM is unreachable.
- **Notification Channels Unconfigured**: `NotificationDispatcher` reports `unconfigured` honestly when `AEGIS_VAPID_PRIVATE_KEY` or `AEGIS_TELEGRAM_BOT_TOKEN` is empty.
- **Process Restart Data Loss**: Expected while `InMemoryAegisRepository` is active; wire and verify `PostgresPostGISRepository` for persistence.

---

## 8. Production Deployment Limitations

This system is a **B.Tech capstone prototype** and is **NOT production-ready**:
1. Default runtime state (`InMemoryAegisRepository`, `SlidingWindowRateLimiter`, `PairingTokenStore`) is single-process RAM only.
2. Horizontal WebSocket fan-out via Valkey Pub/Sub is deferred.
3. 12 external/hardware integrations remain `NOT VERIFIED` (see [`docs/EVALUATION.md`](./docs/EVALUATION.md)).
4. Open Medium security findings `SEC-007`, `SEC-008`, and `SEC-009` remain unresolved.
