# CrowdGuard AI — Deployment Stage 2 Report (Safe GitHub Cleanup & Commit Preparation)

**Date:** 2026-12-06  
**Repository:** `C:\Users\manoj\Desktop\HACKATHON` (`main` @ `e7aa2b415284da7b9fbb74cbdb7602d450165f27`, remote `origin`: `https://github.com/kotramanojkumar/aegis-crowd-safety.git`)  
**Commit / Push Status:** **Not committed, not pushed** (per Stage 2 instructions).

---

## 1. Files Changed & Ignored
- **Modified (`1` file):** [.gitignore](file:///C:/Users/manoj/Desktop/HACKATHON/.gitignore) — Added exclusions for `.env`, `.env.*` (`!.env.example`), `**/.venv/`, `.pytest_cache/`, `node_modules/`, `frontend/dist/`, `data/media/`, `tools/paper-orchestra/`, `.vscode/`, `.idea/`, `.DS_Store`, and `Thumbs.db`.
- **Untracked from Git Index (`23` files via `git rm -r --cached`, local files preserved):**
  - `data/media/clips/2026/12/02/4b8b8e1b820b.mp4`, `ce982cd8c820.mp4` (`2` files)
  - `data/media/snapshots/2026/12/02/8733ddf17f63.jpg`, `951d12dd4ec0.jpg` (`2` files)
  - `frontend/dist/` (`19` generated build files)

## 2. Local Files Preserved & PaperOrchestra Isolation
- **Local Media Preserved:** Confirmed `data/media/clips/2026/12/02/4b8b8e1b820b.mp4` and all local snapshots/uploads remain intact on disk.
- **PaperOrchestra Isolated:** `git check-ignore -v` confirms `tools/paper-orchestra/`, `tools/paper-orchestra/.env`, `tools/paper-orchestra/.venv`, and its nested `.git` are excluded by `.gitignore:32:tools/paper-orchestra/` while remaining intact locally.
- **Stage 15–19 Manuscripts & Evidence:** All `docs/`, `experiments/`, and `research/` artifacts remain preserved locally.

## 3. Secret Scan & Git History Findings
- **Git History (`git log --all --name-only`):** `0` `.env`, `.pem`, `.key`, `.p12`, or `.sqlite3` files found in commit history.
- **Tracked & Non-Ignored Working Tree (`860` files scanned):** `0` Google API keys, `0` OpenAI keys, `0` private key blocks. The `4` RTSP regex matches (`docs/api.md`, `docs/user-manual.md`, `frontend/src/CameraWall.tsx`, `tests/backend/test_cameras_and_vision.py`) are synthetic RFC1918/documentation placeholders (`rtsp://user:pass@192.168.1.50...`, `rtsp://admin:supersecret@10.0.0.5...`).

## 4. Validation & Deployment Source File Review
- **`git diff --check`:** Clean (no whitespace/conflict markers; standard Windows CRLF warnings only).
- **Frontend Production Build:** `cd frontend; npm run build` (`tsc -b && vite build`) **passed** in `4.08 s` (`dist/assets/index-CTz3l0mg.js`, `463.02 kB`).
- **Deployment Files Present:** `Dockerfile`, `render.yaml`, `backend/requirements.txt`, `frontend/package.json`, `frontend/package-lock.json` exist. **Missing:** `.dockerignore` (do not forget to create in Deployment Stage 3 before Render build).

## 5. Remaining Blockers Before Render Free Deployment (To Address in Stage 3)
1. `Dockerfile` currently copies `frontend/dist` (which is now gitignored) instead of running a multi-stage Node build (`npm ci && npm run build`) inside Docker, and omits `models/person-detector.pt` + CPU-only `torch` wheel optimization + `.dockerignore`.
2. `render.yaml` has `CS_AUTO_START_DEMO: "true"`, which risks exceeding Render Free's `512 MB` RAM limit on startup.

## 6. Recommended Commit Contents (When Ready to Commit)
- **Stage & Commit:** `.gitignore`, `README.md`, `backend/`, `vision/`, `frontend/src/`, `frontend/public/`, `frontend/index.html`, `frontend/package.json`, `frontend/package-lock.json`, `tests/`, `samples/`, `docs/`, `experiments/`, `research/` (excluding `research/paperorchestra_input/` or `paperorchestra_raw/` if you want a leaner repo, or keep all `docs/` + `research/`), and index removals (`D data/media/...`, `D frontend/dist/...`).
- **Never Stage:** `tools/paper-orchestra/`, `.env*` (except `.env.example`), `data/`, `models/`, `.venv/`, `frontend/node_modules/`, `frontend/dist/`.
