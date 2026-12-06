# CrowdGuard AI — Deployment Stage 4 Final Pre-Push Configuration Review

**Date:** 2026-12-06  
**Target:** Render Free (`512 MB` RAM, `0.1` shared vCPU, single-origin FastAPI + React, temporary SQLite)  
**Commit / Push / Deploy Status:** **Not committed, not pushed, not deployed**

---

## 1. Confirmed Correction Applied During Stage 4
- **PyTorch CPU-Only Guarantee ([Dockerfile](file:///C:/Users/manoj/Desktop/HACKATHON/Dockerfile#L25-L28)):** Replaced `--extra-index-url` (which searches both PyPI and PyTorch CPU and can still resolve PyPI's CUDA wheels) with a two-step install:
  1. `pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch torchvision`
  2. `pip install --no-cache-dir -r /app/backend/requirements.txt -r /app/vision/requirements.txt` (satisfies `ultralytics`'s `torch`/`torchvision` requirements using the already-installed CPU wheels).

## 2. Independent Review Findings

| Area | Status | Verified Detail |
|---|---|---|
| **Dockerfile & `.dockerignore`** | **`PASS`** | Multi-stage `node:22-alpine` (`npm ci && npm run build`) $\rightarrow$ `python:3.11-slim`, non-root `appuser`, `$PORT` (`8080`), `/healthz`, `116`-file / `7.09 MB` context; `models/`, `data/`, `.venv/`, `tools/`, `research/` excluded. |
| **`render.yaml` & Env Vars** | **`PASS`** | All 7 keys (`PORT`, `CS_ENVIRONMENT`, `CS_JWT_SECRET`, `CS_COOKIE_SECURE`, `CS_AUTO_START_DEMO=false`, `CS_ENCRYPTION_KEY`, `CS_PUBLIC_BASE_URL`) match `backend/app/config.py` / `security.py`. |
| **Security Review** | **`PASS`** | No hardcoded JWT/encryption secrets, `CS_COOKIE_SECURE=true`, single-origin CORS safe, `/api/v1/debug/pipeline` & `/ws/debug` require admin auth, `0` secrets in deployment files. |
| **Demo Functionality (Fresh DB, No Weights)** | **`PASS`** | Verified `GET /`, `/responder`, `/connect` (`200 text/html`), `/healthz` (`200`), `/api/v1/auth/status` (`200 {'initialized': False}`) with `CS_AUTO_START_DEMO=false` and no camera/model dependencies. |
| **Git Hygiene** | **`PASS`** | `0` `.env`, `.sqlite3`, `data/media/`, `frontend/dist/`, `tools/`, or `models/` files tracked; Stage 17–19 manuscripts preserved locally. |
| **Docker Build** | **`NOT EXECUTED`** | `docker` CLI is unavailable locally; real Linux container build & Render Free RAM footprint will be verified on first Render deploy. |

## 3. Validation Suite Results
1. **YAML validation (`render.yaml`):** `PASS`
2. **Frontend production build (`npm run build`):** `PASS` (`4.47 s`)
3. **Python module imports (`main`, `config`, `atzri`, `pipeline`, `scheduler`):** `PASS`
4. **Fresh SQLite startup & SPA/API endpoints:** `PASS` (`200 OK` on `/`, `/responder`, `/connect`, `/healthz`, `/api/v1/auth/status`)
5. **Tracked sensitive/generated check (`git ls-files`):** `PASS` (`[]`)
6. **Deployment secret scan & `git diff --check`:** `PASS`
7. **Local Docker build:** `NOT EXECUTED` (`docker` CLI absent)

## 4. Remaining Risks
1. Render Free `512 MB` RAM limit: UI/RBAC/ATZRI/incidents/PWA demo is expected to run cleanly with `CS_AUTO_START_DEMO=false`, **but** manually starting a live PyTorch YOLO camera stream on Render Free risks `OOMKilled` (`539.48 MB` Peak RSS measured locally for 1 worker).
2. Ephemeral SQLite on Render Free resets on sleep/restart (re-run `/setup` before live demo).

## 5. Exact Files Intended for the Next Commit
- **Deployment & Ignore:** `.gitignore`, `.dockerignore`, `Dockerfile`, `render.yaml`
- **Application Code & Assets:** `README.md`, `backend/`, `vision/`, `frontend/index.html`, `frontend/package.json`, `frontend/package-lock.json`, `frontend/public/`, `frontend/src/`, `tests/`, `samples/`
- **Research & Docs:** `docs/`, `experiments/`, `research/`
- **Index Removals:** `data/media/...` (`4` legacy files), `frontend/dist/...` (`19` generated files)
- **Excluded (Never Stage):** `tools/paper-orchestra/`, `.env*` (except `.env.example`), `data/`, `models/`, `.venv/`, `frontend/node_modules/`, `frontend/dist/`

---

## Final Verdict

**`READY FOR COMMIT`** *(conditional on Render's first cloud Docker build succeeding within Render Free's build/memory limits).*
