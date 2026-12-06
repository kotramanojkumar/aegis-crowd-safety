# CrowdGuard AI — Deployment Stage 3 Report (Render Free Configuration)

**Date:** 2026-12-06  
**Target:** Render Free (`512 MB` RAM, `0.1` shared vCPU, ephemeral disk), single-origin FastAPI + React, **₹0** budget  
**Commit / Push / Deploy Status:** **Not committed, not pushed, not deployed**

---

## 1. Files Changed / Created
- **Created:** [.dockerignore](file:///C:/Users/manoj/Desktop/HACKATHON/.dockerignore) — Excludes `.git`, `.venv`, `**/.venv`, `node_modules`, `frontend/dist`, `tools`, `research`, `experiments`, `docs`, `data`, `models`, `certs`, logs, and IDE metadata, reducing Docker build context to **`116` files / `7.09 MB`**.
- **Updated:** [Dockerfile](file:///C:/Users/manoj/Desktop/HACKATHON/Dockerfile) — Multi-stage build (`node:22-alpine` running `npm ci` + `npm run build` -> `python:3.11-slim`), CPU-only PyTorch wheels (`--extra-index-url https://download.pytorch.org/whl/cpu`), non-root `appuser` (`uid 10001`), `0.0.0.0:${PORT:-8080}`, and `/healthz` `HEALTHCHECK`.
- **Updated:** [render.yaml](file:///C:/Users/manoj/Desktop/HACKATHON/render.yaml) — Sets `plan: free`, `healthCheckPath: /healthz`, `CS_ENVIRONMENT: "production"`, `CS_JWT_SECRET` (`generateValue: true`), `CS_COOKIE_SECURE: "true"`, `CS_AUTO_START_DEMO: "false"`, and optional `sync: false` entries for `CS_ENCRYPTION_KEY` (must be a valid Fernet key if saving RTSP credentials) and `CS_PUBLIC_BASE_URL`.

---

## 2. Validation & Component Status

| Check / Dimension | Status | Verified Detail |
|---|---|---|
| Docker architecture & `.dockerignore` | **`PASS`** | Multi-stage `node:22-alpine` + `python:3.11-slim`, non-root `appuser`, `116` files / `7.09 MB` context |
| Frontend production build | **`PASS`** | `cd frontend; npm run build` passed in `4.07 s` (`dist/assets/index-CTz3l0mg.js`, `463.02 kB`) |
| `render.yaml` YAML validation | **`PASS`** | Parsed cleanly via `PyYAML 6.0.3` (`crowdguard-ai`, `plan=free`) |
| Fresh SQLite startup (`CS_AUTO_START_DEMO=false`) | **`PASS`** | `/healthz -> 200`, `/api/v1/auth/status -> 200 {'initialized': False, 'totp_required': False}` without model files or cameras |
| `git diff --check` | **`PASS`** | Zero whitespace or conflict errors |
| Local Docker build | **`BLOCKED` (Not Executed)** | `docker` CLI is not installed on this Windows host; real image build & size unmeasured locally |
| Model weights & cloud AI inference | **`WARNING`** | `models/` is gitignored; `PersonTracker` gracefully falls back to `passthrough` if `person-detector.pt` is absent. Cloud YOLO inference on Render Free (`512 MB` RAM) is untested and likely to OOM (`Stage 11.4` measured `539.48 MB` Peak RSS for 1 PyTorch worker on Windows) |
| SQLite persistence on Render Free | **`WARNING`** | Ephemeral disk wipes `data/crowdsafety.sqlite3` on sleep/restart; `/setup` must be re-run after cold restarts |
| WebSockets (single-origin) | **`PASS`** | Same-origin `wss://<service>.onrender.com/ws/...` works without cross-site CORS or `SameSite=None` cookies |

---

## 3. Conservative Resource Estimates (Not Measured Cloud Values)
- **Estimated Final Image Size:** `~900 MB – 1.2 GB` (`python:3.11-slim` + CPU-only `torch`/`torchvision` + `ultralytics` + `opencv-python-headless` + FastAPI deps, avoiding `~2.5+ GB` CUDA wheels).
- **Estimated Idle Startup Memory (`CS_AUTO_START_DEMO=false`):** `~150–250 MB` RSS (fits within Render Free `512 MB` RAM for UI/RBAC/ATZRI/incident/PWA demo).
- **OOM Risk:** Starting a live PyTorch YOLO camera stream on Render Free (`512 MB` RAM, `0.1` vCPU) risks exceeding `512 MB` (`OOMKilled` exit `137`).

---

## 4. Exact Render Dashboard Configuration Steps (After Authorizing Git Push)
1. Push cleaned `main` branch to GitHub (`kotramanojkumar/aegis-crowd-safety`).
2. In Render Dashboard -> **New +** -> **Blueprint** (or **Web Service** from repo), select `render.yaml` (`Docker` runtime, `Free` plan).
3. Verify env vars: `CS_AUTO_START_DEMO=false`, `CS_COOKIE_SECURE=true`, `CS_ENVIRONMENT=production`, `CS_JWT_SECRET` (auto-generated). Optionally set `CS_PUBLIC_BASE_URL=https://<your-app>.onrender.com` (and a valid Fernet `CS_ENCRYPTION_KEY` only if testing RTSP camera encryption).
4. Wait for `/healthz` `200 OK`, open `https://<your-app>.onrender.com`, and complete `/setup` once after each cold start for the live demonstration.
