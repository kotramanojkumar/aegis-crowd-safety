# CrowdGuard AI — Landing Page Claims Audit & Release Polish Report

**Scope:** Technical claim verification of `frontend/src/LandingPage.tsx` against actual backend/vision code and tests, UX/accessibility review, JS bundle optimization in `frontend/src/App.tsx`, and multi-viewport browser verification.  
**Date:** 2026-12-06

---

## 1. Technical Claim Verification Matrix

| Landing Page Claim | Code / Test Evidence | Initial Status | Action / Final Status |
| :--- | :--- | :---: | :--- |
| **ATZRI 7+1 formula & signals** (`wD, wO, wM, wF, wZ, wE, wP` + env) | `vision/atzri.py` (`ATZRIWeights`, `ATZRIEngine.assess_zone`) + `test_atzri_and_motion.py` | **VERIFIED** | Retained (**VERIFIED**) |
| **Env risk & double-counting prevention** (Heat Index, AQI, weather, 0.5× stale) | `vision/atzri.py` (`EnvironmentSignal.normalized_risk`, `compute_heat_index_c`) | **VERIFIED** | Retained (**VERIFIED**) |
| **Forecast horizon** (`5–15 min` on initial page) | `vision/predictive_ai.py:109` (`horizons_min=(1, 3, 5)`, `>=5` obs, `heuristic_uncertainty_band`) | **INCORRECT** | Corrected to **`1–5 min`** (**VERIFIED**) |
| **6 ingestion modes & uploads** (`up to 3 GB` uploads on initial page) | `backend/app/routes_cameras.py:32,236` (`rtsp\|http\|onvif\|webcam\|file\|mobile`; `/upload` returns `410 Gone`) | **INCORRECT** | Corrected to **`Local / Sample Video & Photo Streams (uploads disabled)`** (**VERIFIED**) |
| **Zero-persistence & RAM-only 60-frame buffer** | `vision/pipeline.py` (`FrameRingBuffer(maxlen=60)`), `test_privacy_zero_media.py`, Stage 6.2 FS diff | **VERIFIED** | Retained (**VERIFIED**) |
| **Anonymous camera-scoped ByteTrack IDs & optional blur** | `vision/pipeline.py` (`tracker="bytetrack.yaml"`, `blur_faces`) | **VERIFIED** | Retained (**VERIFIED**) |
| **Tracker stack** (`ByteTrack, BoT-SORT` on initial page) | `vision/pipeline.py:142` uses `bytetrack.yaml`; `BoT-SORT` is only in `vision/evaluate_models.py` | **PARTIALLY VERIFIED** | Qualified as **`ByteTrack (live)`** (**VERIFIED**) |
| **RBAC role count** (`5 roles` on initial page) | `backend/app/rbac.py:44-54` (`DEFAULT_ROLES` defines **9** roles) | **INCORRECT** | Corrected to **`9 default RBAC roles`** (**VERIFIED**) |
| **Argon2, JWT + HttpOnly cookie, TOTP 2FA, Fernet URI encryption** | `backend/app/security.py` (`PasswordHasher`, `pyjwt`, `pyotp`, `Fernet`), `routes_auth.py:100` (`httponly=True`) | **VERIFIED** | Retained (**VERIFIED**) |
| **WebSocket venue isolation** (`/ws/live`) | `backend/app/routes_ws.py` (`assert_venue_access`, per-tick token/active check) + `test_stage3_3_security_isolation.py` | **VERIFIED** | Retained (**VERIFIED**) |
| **Incidents, playbooks, P1–P4 prioritization, Responder PWA & `/respond/{token}`** | `routes_incidents.py`, `routes_playbooks.py`, `routes_alerts.py`, `routes_responder_pwa.py` | **VERIFIED** | Retained (**VERIFIED**) |
| **Bounded adaptive scheduler & separated telemetry** | `vision/scheduler.py`, `vision/pipeline.py`, `test_stage5_1_scheduler.py` | **VERIFIED** | Retained (**VERIFIED**) |
| **Historical aggregate analytics (`OccupancySnapshot`)** | `vision_bridge.py`, `routes_analytics.py`, `test_stage4_1_phase2_snapshots.py` | **VERIFIED** | Retained (**VERIFIED**) |
| **CPU benchmarks** (`31.2 FPS` ONNX, `26.8 FPS` PyTorch, `17.0–17.8` 4-cam sustained) | `docs/stage5_2_model_eval_results.json` (45 frames) & `stage5_11_sustained_results.json` (3 min) | **PARTIALLY VERIFIED** | Qualified single-cam numbers with **`(45f sample)`** (**VERIFIED**) |

---

## 2. Visual, UX & Performance Findings
1. **JS Bundle Code-Splitting (`frontend/src/App.tsx`):**
   - Converted 17 route/tab panels (`PhoneConnect`, `ResponderPwaApp`, `ResponderPage`, `DebugPage`, and all Control Room tab panels) to `React.lazy()` + `<Suspense>`.
   - **Before:** `index-DZXxMmCH.js` **`687.21 kB`** (`188.63 kB` gzip) with Vite `> 500 kB` chunk warning.
   - **After:** `index-Cif5WCgs.js` **`462.35 kB`** (`144.25 kB` gzip) — **-224.86 kB (-32.7%)**, zero Vite chunk warnings.
2. **Below-the-Fold Image Lazy Loading (`frontend/src/LandingPage.tsx`):** Added `loading="lazy"` to `control-room-overview.png`, `atzri-multi-signal.jpg`, and `privacy-architecture.jpg`.
3. **Mega-Menu Left-Edge Clipping (`1280x800`) Fixed:** Changed dropdown from `left-1/2 -translate-x-1/2 w-[740px]` (clipped at `x = -103.96px`) to `left-0 w-[680px] max-w-[calc(100vw-2rem)]` (verified at `x = 226.11px`, `right = 906.11px`).
4. **Mobile Hero Pill Dot (`390x844`) Fixed:** Added `shrink-0` so the indicator dot stays `8px × 8px` circular when text wraps.

---

## 3. Build, Test & Browser Verification Results
- **TypeScript + Vite Build (`cd frontend; npm run build`):** **PASS** (`4.58s`, `2024 modules transformed`, `0` chunk warnings).
- **Vitest (`cd frontend; npx vitest run`):** **PASS** (`2` files, `5` tests passed in `805ms`).
- **Multi-Viewport Browser Verification (`http://localhost:8080/`):**
  - Desktop (`1280x800`), Intermediate (`878x710`), and Mobile (`390x844`): **0** horizontal overflow, **0** console errors, **0** HTTP `4xx`/`5xx` errors, all **11** site/workflow images loaded (`HTTP 200`), and all interactive controls (Platform mega-menu, `01`–`06` workflow tabs, FAQ accordion, mobile hamburger menu) verified.
- **Limitation:** Authenticated Control Room lazy-chunk transitions after login were verified via TypeScript/Vite build, not interactively in the browser (no plaintext password exposed on public page).
