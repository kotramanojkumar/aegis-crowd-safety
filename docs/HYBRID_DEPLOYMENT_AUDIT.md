# Aegis Crowd Safety — Hybrid Deployment Readiness Audit (Stage 1)

**Audit Baseline**: Git `master` at Phase 7 checkpoint `8b426c0` (with untracked `presentation/` academic package).  
**Scope**: Readiness assessment for **Mode A (Cloud/Online)**, **Mode B (Local Windows)**, and **Hybrid Synchronization** without splitting into two unrelated codebases.

---

## 1. Git & Workspace Baseline
- **Branch**: `master`
- **Latest Commit**: `8b426c0` (`docs(phase-7): complete Aegis Crowd Safety capstone documentation and delivery package`)
- **Preserved History**: `fc27d6d` (Phase 6), `4c755b2` (Phase 5), `8016d48` / `d6ef154` (Phase 4), `50059d0` / `d6e8f7d` (Phase 3), `b18d10b` (Phase 2), `b868a7f` (Phase 1), `326066c` (Init).
- **Working Tree**: Clean on all tracked files (`?? presentation/` only).

---

## 2. Readiness Assessment (8 Required Audit Questions)

### 2.1 Components Already Supporting Local Deployment
- **Edge Vision (`edge/`)**: `USBCameraAdapter` (`cv2.CAP_DSHOW`), `RTSPCameraAdapter`, `SimulatedCameraAdapter`, `YOLOXNanoDetector` (`models/yolox_nano.onnx`), `ByteTracker`, `TripwireCounter`, `HomographyCalibrator`, `HybridOccupancyEstimator`, `DangerZoneMonitor`, `PhysicsCongestionDetector`, and `EdgeVisionPipeline` run natively on Windows without internet.
- **Backend (`backend/`)**: FastAPI v0.3.0 (`backend/main.py`) runs locally on `uvicorn` with `InMemoryAegisRepository` and `HaversineRouteEstimator` fallback when OSRM is offline.
- **Frontends (`dashboard/`, `responder-pwa/`)**: Both Vite + React apps build cleanly and default to `http://localhost:8000` (`VITE_API_BASE_URL`) and `ws://localhost:8000/ws/dashboard` (`VITE_WS_URL`).
- **Docker Infra (`infra/docker-compose.yml`)**: Defines `postgres` (`postgis/postgis:16-3.4`), `valkey` (`valkey/valkey:8-alpine`), and `osrm` (`osrm/osrm-backend:latest`).

### 2.2 Components Requiring Changes for Public Cloud Deployment
1. **Operating Mode Configuration (`backend/config.py`)**: Currently only has `environment` (`development` / `production`), no explicit `deployment_mode` (`local` / `cloud` / `hybrid`), no `trusted_proxies`, no `enable_api_docs` toggle, and hardcoded `localhost:5173`/`5174` CORS origins in `backend/main.py`.
2. **PostgreSQL Repository (`backend/database.py`)**: `get_repository()` returns a process-global `InMemoryAegisRepository()`, which loses all state on restart.
3. **Rate Limiter (`backend/middleware.py`)**: `SlidingWindowRateLimiter` uses process-local RAM (`_SlidingWindowStore`); needs optional Valkey-backed enforcement for multi-worker/cloud deployments.
4. **Security Blockers**: `SEC-007`, `SEC-008`, `SEC-009` remain open; OpenAPI `/docs` and `/redoc` are enabled by default in `FastAPI(...)`.
5. **Frontend Build Configs**: `dashboard` and `responder-pwa` must accept production HTTPS `VITE_API_BASE_URL` and `VITE_WS_URL` without embedding `localhost` fallbacks in production bundles.

### 2.3 PostgreSQL Repository CRUD Parity (`backend/database.py`)
- **Finding**: **NO — `PostgresPostGISRepository` does NOT have CRUD parity.**
- **Evidence**:
  - `AegisRepository` Protocol defines **25** methods (`zones`, `cameras`, `incidents`, `responders`, `telemetry`, `audit_logs`).
  - `InMemoryAegisRepository` implements all **25** methods.
  - `PostgresPostGISRepository` currently implements only **2** domain methods (`list_zones`, `append_audit_log`).
- **Required Action**: Implement full CRUD parity in `PostgresPostGISRepository` (and/or a clean SQLite/PostgreSQL persistent repository abstraction) and wire `get_repository()` via `AEGIS_DATABASE_URL` / `AEGIS_DEPLOYMENT_MODE` so both local persistent DB and cloud PostgreSQL/PostGIS share the exact same domain contract.

### 2.4 Local & Cloud Database Coexistence
- **Finding**: **YES — via `AegisRepository` protocol + environment-driven factory.**
- Local mode can use PostgreSQL/PostGIS in Docker (`infra/docker-compose.yml`) OR a zero-dependency local persistent SQLite fallback when Docker/Postgres is unavailable, while Cloud mode uses managed PostgreSQL/PostGIS (`AEGIS_DATABASE_URL`). Both share `AegisRepository` and `backend/migrations/001_initial_schema.sql` (for Postgres).

### 2.5 Edge Authenticated Telemetry Support
- **Finding**: **PARTIAL — Protocol exists, HTTP client missing.**
- `edge/telemetry/__init__.py` defines `TelemetryEvent` and `TelemetryPublisher` protocol, and `backend/telemetry_ingest.py` exposes `POST /api/v1/telemetry/counts` (requiring `Role.admin | supervisor | security` JWT).
- However, `edge/` has **no** HTTP/TLS publisher implementation yet, no edge installation identity (`edge_id`), no event sequence numbers, and no conversion from `TelemetryEvent` to `TelemetryCountEvent`.

### 2.6 Offline Event Buffering Support
- **Finding**: **PWA only; NOT implemented on `/edge`.**
- `responder-pwa/src/offline/queue.ts` implements an offline action queue for responders.
- `/edge` has `BoundedFrameQueue` (RAM-only video frame drop-oldest queue, max 4) and `backend/telemetry_ingest.py` has `TelemetryBuffer` (in-memory dict), **neither** of which is a persistent bounded disk queue for telemetry/incident events surviving process/machine restarts.

### 2.7 Incomplete Integrations (from Phase 7 `NOT VERIFIED` Register)
- Live PostgreSQL/PostGIS CRUD & migrations
- Live OSRM `foot.lua` routing
- Live MediaMTX / RTSP streaming
- Physical phone camera LAN HTTPS pairing
- Live DM-Count `.onnx` checkpoint inference
- Live Web Push (`pywebpush`) & Telegram Bot delivery
- Physical Android PWA offline E2E

### 2.8 Security Issues Blocking Public Exposure
1. **`SEC-007` (OPEN, Medium)**: `responder-pwa/src/api/client.ts` stores bearer JWT in `window.localStorage` (XSS token theft risk).
2. **`SEC-008` (OPEN, Medium)**: `backend/pairing.py` emits `https://` pairing URLs without host/TLS validation and lacks background pruning of expired `_PairingRecord` / `_CameraSessionRecord` entries.
3. **`SEC-009` (OPEN, Medium)**: `backend/pairing.py` reads the full request body (`await upload.read()` / `await request.body()`) into RAM before checking `MAX_FRAME_BYTES` (10 MiB).
4. **Additional Public-Exposure Blockers**:
   - Hardcoded `localhost:5173`/`5174` CORS in `backend/main.py` (needs env-driven `AEGIS_CORS_ORIGINS` without wildcards).
   - Process-local `SlidingWindowRateLimiter` (needs Valkey-backed option when `AEGIS_VALKEY_URL` is configured).
   - Unconditional `/docs`, `/redoc`, `/openapi.json` exposure in production.
   - Missing `ProxyHeadersMiddleware` / trusted proxy handling behind reverse-proxy TLS termination.
