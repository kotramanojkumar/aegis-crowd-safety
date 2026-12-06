# CROWDGUARD AI — FINAL SYSTEM ACCEPTANCE REPORT (STAGE 5.11 – STAGE 6.13)

**Date:** 2026-12-06  
**Hardware / OS:** Windows 11, Intel Core i7-1360P (CPU), Python `3.14.0`, PyTorch `2.14.1+cpu` (`CUDA: False`), ONNX Runtime `1.32.0`, OpenCV `4.14.0`, Ultralytics `8.4.185`.

---

## A. Executive Summary
CrowdGuard AI's core platform (FastAPI + SQLite WAL + React 19/TypeScript + YOLOv8n/ByteTrack + ATZRI 7+1 + Multi-Venue RBAC + Zero-Persistence Privacy) has completed Stage 5.11, Stage 6, and Stage 6.13 blocker remediation. Both Stage 6.13 blockers—**Alembic migration drift** (`d3d18ff940f5_sync_stages_3_to_5_schema.py` syncing all `42` ORM tables) and **RTSP worker shutdown blocking** (`CAP_FFMPEG` 1500ms open/read timeouts + 3.0s `stop()` join)—are remediated and verified. Remaining gaps are external/infrastructure-only (no live external RTSP camera server, no PostgreSQL service, no Web Push VAPID delivery, and no human-annotated CV ground-truth dataset), yielding a **CONDITIONAL PASS** for production/research-grade deployment and **READY** for local development and controlled demonstration.

---

## B. Test Summary

| Suite / Check | Run | Passed | Failed | Skipped | Not Tested / Partially Validated |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Backend & System Pytest** (`tests/backend tests/test_system.py`) | 113 | 113 | 0 | 0 | Includes 3 Alembic migration tests & 3 RTSP/stalled/file shutdown tests |
| **Frontend Vitest** (`npx vitest run`) | 5 | 5 | 0 | 0 | `stage5_6.test.ts` (3), `stage3_1.test.ts` (2) |
| **Frontend Production Build** (`tsc -b && vite build`) | 1 | 1 | 0 | 0 | `6.19s` (`index-B-nPPTWW.js` `687.21 kB`) |
| **Stage 5.11 Reliability & 3-min/level Sustained Run** | 5 | 5 | 0 | 0 | Sustained run shortened to 3 min/level (`180s` × 3) |
| **Stage 6.1–6.13 Validation Scripts & Benchmarks** | 5 | 5 | 0 | 0 | External RTSP, PostgreSQL runtime, Web Push, human-GT CV metrics, authenticated browser walk |

---

## C. Feature Acceptance Matrix

| Feature | Test Coverage | Actual Result | Limitations |
| :--- | :--- | :---: | :--- |
| **Alembic Migrations & Schema Sync** | `test_stage6_13_migrations.py` (`3/3`: fresh 42-table match, `e2e7d1256d0d` upgrade preserving data, `CS_SKIP_CREATE_ALL=1` startup) | **PASS (SQLite)** | PostgreSQL runtime migration **NOT TESTED** (no local PG service) |
| **RTSP / Slow Stream Shutdown & Lifecycle** | `test_stage6_13_rtsp_shutdown.py` (`3/3`: unreachable RTSP, stalled TCP socket, repeated start/stop + sample video) | **PASS (Local)** | Live external physical RTSP camera **NOT TESTED**; ONVIF **NOT IMPLEMENTED** |
| **Adaptive Scheduler & Telemetry** | `test_stage5_1_scheduler.py` (`5/5`) + 3-min/level sustained run | **PASS** | Sustained run shortened to 3 min/level |
| **Zero-Persistence Privacy** | Static recursive grep + runtime `data/` FS diff (`stage6_camera_privacy_validation.py`) + `test_privacy_zero_media.py` | **PASS** | Host OS/external network privacy outside app scope |
| **Auth, RBAC, Multi-Venue & WS** | `test_stage3_3`, `test_stage3_5`, `test_stage3_7`, `test_security_checklist.py` | **PASS** | Automated app tests only; no external pentest / `pip-audit` |
| **ATZRI & Predictive Risk** | `test_atzri_and_motion.py`, `test_stage5_4_predictive_atzri.py`, `stage6_sec_db_atzri_api.py` | **PASS** | Heuristic uncertainty band; no held-out real-world calibration |
| **Zones, Tripwires, Analytics** | `test_stage4_1_phase2_snapshots.py`, `test_stage5_3_crowd_intelligence.py` | **PASS** | Physical multi-camera overlap homography not field-tested |
| **Incidents, Responders & PWA** | `test_stage4_1_phase6_mobile_responders.py`, `test_stage5_5_alert_prioritization.py` | **PARTIAL** | Messaging adapters in `dry_run`; Web Push (`pywebpush`) **NOT IMPLEMENTED** |
| **Frontend & Observability** | `npm run build`, `vitest`, live browser verification on `http://localhost:8080/`, `/healthz` | **PASS (Public/Build)** | Authenticated multi-tab browser walk **NOT TESTED** |

---

## D. Performance Results (`samples/demo_crowd.mp4`, `models/person-detector.pt`)
- **Stage 5.10 Short Burst (8.0s):** `N=1`: `8.4 FPS` (`p95 85.16 ms`), `N=2`: `17.2 FPS` (`p95 ~74.7 ms`), `N=4`: `21.6 FPS` (`p95 115.5–120.9 ms`, `peak_conc 4/4`, `0` drops, `[38,38,37,37]` adaptive skips).
- **Stage 5.11 Sustained (180s = 3 min per `N`, sampled every 60s):**
  - **`N=1`:** Agg FPS `12.3 → 12.2 → 11.8`, p95 `37.84 → 38.12 → 40.01 ms`, RSS `522.33 → 522.43 MB`, CPU `52.4–55.2%`, `0` drops/timeouts.
  - **`N=2`:** Agg FPS `9.7 → 9.9 → 9.4`, p95 `49.23–50.75 → 54.09–55.37 ms`, RSS `684.52 → 686.27 MB`, CPU `92.6–93.1%`, `0` drops/timeouts.
  - **`N=4`:** Agg FPS `17.1 → 17.0 → 17.8`, p95 `72.32–82.06 → 70.88–81.72 ms`, RSS `995.31 → 994.54 MB`, CPU `99.6–100.0%`, `peak_conc 4/4`, `0` capture failures / overflows / timeouts.

---

## E. Privacy & Security Acceptance
- **Privacy:** `0` `cv2.imwrite` / disk `VideoWriter` / biometric imports; runtime `data/` FS diff during active inference + `blur_faces=True` returned `new_files=[]`, `modified=[]`; `OccupancySnapshot` stores aggregates only.
- **Security:** `401` on unauthenticated API & SQLi probes, `422` on malformed JSON, RBAC privilege-escalation guards, cross-venue IDOR/BOLA isolation, and WebSocket `1008` closure on invalid/revoked/unauthorized tokens.

---

## F. AI & Research Validity
- **Model-to-Model Agreement (45 frames, `samples/demo_crowd.mp4`):** `YOLOv8n-ONNX + ByteTrack` (`31.20 FPS`, `mean=32.06 ms`, `p95=34.41 ms`, `mean_abs_count_diff_vs_yolov8n_pt=0.022`) vs `YOLOv8n-PyTorch + ByteTrack` (`26.75 FPS`, `mean=37.38 ms`) vs `BoT-SORT` (`24.59 FPS`) vs `OpenCV HOG+SVM` (`6.11 FPS`, diff `2.489`).
- **Not Evaluated:** Detection mAP/Precision/Recall, Tracking IDF1/HOTA/MOTA, and Crowd-Counting MAE/RMSE (no human-annotated ground truth or density-map counting model).

---

## G. Remaining Unverified / External Items
1. **PostgreSQL Runtime:** Migration compatibility tested on SQLite only (`NOT TESTED` on live PostgreSQL).
2. **Live External RTSP / Multi-Camera Hardware Pilot:** Local unreachable/stalled RTSP, sample video, and USB webcam `0` (`1280x720`) verified; physical multi-camera RTSP LAN pilot `NOT TESTED`.
3. **Web Push & Live Messaging:** `pywebpush` end-to-end delivery `NOT IMPLEMENTED`; SMTP/Telegram/Twilio run in `dry_run` without live credentials.
4. **Annotated CV Ground Truth:** Required for publication-grade detection/tracking/counting accuracy claims.
5. **Authenticated Multi-Tab Browser Walkthrough & External Security Pentest:** `NOT TESTED`.

---

## H. Deployment Readiness
- **Local Development:** **READY**
- **Controlled Demonstration:** **READY** (sample videos / local USB webcam / mobile pairing)
- **Physical Camera Pilot:** **CONDITIONAL** (RTSP timeout & shutdown fixed; requires live physical RTSP field test)
- **Research Evaluation:** **CONDITIONAL** (software ablations & CPU benchmarks reproducible; requires annotated external datasets)
- **Production Deployment:** **CONDITIONAL / NOT READY** (SQLite Alembic drift resolved; requires PostgreSQL verification, Web Push/live notification verification, and external security/load testing)

---

## I. Final Verdict
**CONDITIONAL PASS** — All automated software, security, privacy, Alembic migration (`42/42` tables), and bounded RTSP shutdown (`113/113` backend/system pytest, `5/5` Vitest, `tsc -b && vite build`) checks pass after Stage 6.13 remediations, with only external infrastructure/hardware items (PostgreSQL, live RTSP cameras, Web Push, and human-annotated CV datasets) remaining untested.
