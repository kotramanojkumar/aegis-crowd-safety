# CROWDGUARD AI — STAGE 5.9: INDEPENDENT TECHNICAL, PERFORMANCE & RESEARCH ACCEPTANCE AUDIT

**Audit Mode:** Read-Only Independent Verification (No application source edits, no DB mutations, no deploy/commit/push)  
**Reference:** `docs/STAGE5_MASTER_REPORT.md`

---

## 1. Technical Findings & Audit Ratings Summary

| Audit | Scope | Rating | Key Independent Finding |
| :--- | :--- | :---: | :--- |
| **Audit 1** | Performance Engineering (`vision/scheduler.py`, `pipeline.py`) | **PARTIAL** | Bounded queues (`0/1`), fair multi-stream scheduling, and `critical` priority preservation verified; however, `metrics.dropped_frames` conflates intentional adaptive skips with frame read drops, `acquire_slot(timeout=0.25)` proceeds even on timeout, and under 91.5%+ host CPU `N=2` ran at `5.2 FPS/stream` (below 8 FPS target). |
| **Audit 2** | Model Evaluation (`vision/evaluate_models.py`) | **PARTIAL** | Identical input/resolution/warmup/settings verified across PyTorch+ByteTrack (`24.05 FPS`), ONNX+ByteTrack (`6.76 FPS`), PyTorch+BoT-SORT (`18.23 FPS`), and HOG+SVM (`3.86 FPS`); **however**, reported `count_mae_vs_baseline` is cross-model agreement vs PyTorch+ByteTrack — **true ground-truth accuracy (mAP, MAE, IDF1, HOTA) is `NOT VALIDATED`** (`ShanghaiTech`/`MOT20` not downloaded). |
| **Audit 3** | Crowd Intelligence (`vision/analytics.py`, `vision_bridge.py`) | **PASS** | Growth rate, capacity utilization, density trend, surge, flow collapse, counterflow, tripwire imbalance, dwell `1.5s` flicker grace, and `_crossed_cooldown` pruning verified; `scene_events` explicitly label `confidence_type: "heuristic_evidence_score"`. |
| **Audit 4** | ATZRI & Prediction (`vision/predictive_ai.py`, `routes_ai.py`) | **PARTIAL** | ATZRI 7+Env math, freshness, hysteresis, `insufficient_data` guard (`n < 5`), and early warnings verified; **however**, the `"95% confidence interval"` (`1.96 * rmse * sqrt(1 + 0.15*h)`) is a **heuristic uncertainty band**, not statistically validated on held-out time-series coverage. |
| **Audit 5** | Emergency Response (`routes_alerts.py`, `vision_bridge.py`) | **PASS** | `P1–P4` scoring (`0–100`), `priority_reasons`, `sort_by=priority`, dedup, incident correlation (`"intrusion"` included), responder sync, and RBAC/multi-venue isolation verified; operator judgment is never overridden. |
| **Audit 6** | Dashboard (`App.tsx`, `SystemHealthPanel.tsx`, `AlertsPanel.tsx`, `AnalyticsPanel.tsx`) | **PARTIAL** | Metrics originate from backend APIs, WS reconnect (`1s–15s`), responsive desktop/mobile landing (`200 OK`, `0` console errors), and Vitest (`5/5`) verified; authenticated multi-panel live browser click-through on production DB was **not executed** (`NOT TESTED` live auth UI) to preserve production records. |
| **Audit 7** | Privacy & Security (`test_privacy_zero_media.py`, Stage 3/4.1 suites) | **PASS** | `104/104` backend/system tests pass; `Select-String` confirms `0` `cv2.imwrite` / `VideoWriter` disk writes; `OccupancySnapshot` stores aggregate metrics only; zero person-level DB tracking. |
| **Audit 8** | Research Reproducibility (`run_stage5_experiments.py`, `docs/`) | **PARTIAL** | Re-running `run_stage5_experiments.py` reproduced exact RQ3, RQ4, RQ5 JSON/CSV outputs and regenerated `docs/figures/rq4_atzri_ablation.png`; RQ3–RQ5 remain controlled synthetic experiments, and RQ2 dense-crowd hybrid counting remains `NOT TESTED` without public datasets. |
| **Audit 9** | Final Regression (Backend, Frontend, Runtime) | **PASS** | `104 passed` backend/system (`83.34s`), `tsc -b && vite build` (`5.32s`), Vitest `5 passed` (`1.01s`), Uvicorn `PID 5864` serving `http://0.0.0.0:8080`. |

---

## 2. Independent Performance Reproduction (`samples/demo_crowd.mp4`, Warm PyTorch CPU)

Independently reproduced with warm YOLO initialization (`8.0s` sustained run per `N`):

| Streams (`N`) | Per-Camera FPS | Aggregate FPS | p95 Latency (ms) | Skipped/Dropped | Degraded Cams | Host CPU | RSS Memory (MB) |
| :---: | :--- | :---: | :--- | :--- | :---: | :---: | :---: |
| **1** | `[12.1]` | `12.1` | `[36.7]` | `[8]` | `0` | `56.5%` | `396.3 → 530.6` |
| **2** | `[5.2, 5.2]` | `10.4` | `[51.5, 48.1]` | `[61, 62]` | `2` (CPU `91.5%`) | `91.5%` | `425.9 → 683.9` |
| **4** | `[5.2, 4.7, 4.7, 4.9]` | `19.5` | `[56.5, 66.0, 64.4, 64.9]` | `[62, 59, 59, 59]` | `4` | `100.0%` | `476.8 → 985.1` |

- **Fairness Verified:** Across `N=4`, every camera received `4.7–5.2 FPS` (`59–62` skipped frames); no low-priority camera was starved or silently stopped.
- **Physical Camera Hardware:** `NOT TESTED` (no physical USB/RTSP cameras attached).

---

## 3. Evidence Classification (Strict Separation)

- **Demonstrated / Automated Software Results:** RBAC/IDOR isolation, zero-persistence camera privacy (`10/10`), `OccupancySnapshot` pipeline, scheduler unit logic, alert prioritization, Vitest (`5/5`), Vite build (`5.32s`), full backend/system suite (`104/104`), landing/mobile browser shell (`200 OK`, `0` errors).
- **Sample-Video Results (`samples/demo_crowd.mp4`):** Single-stream PyTorch/ONNX/BoT-SORT/HOG benchmarks, 1/2/4-stream scaling, real ATZRI + `OccupancySnapshot` integration.
- **Synthetic / Controlled Results:** RQ3 sub-capacity counterflow, RQ4 ATZRI ablations, RQ5 alert prioritization ranking.
- **Public-Dataset / Ground-Truth Results:** **NONE** (`NOT TESTED` — `ShanghaiTech`, `UCF-QNRF`, `JHU-CROWD++`, `NWPU-Crowd`, `MOT17/20` are `not_downloaded`).
- **Physical Hardware Results:** **NONE** (`NOT TESTED`).

---

## 4. Minor Defects & Overclaim Corrections Recommended (No Code Modified in Audit)

1. Separate `skipped_frames` (intentional adaptive stride) from `dropped_frames` (actual capture read failures) in `CameraMetrics` (`vision/pipeline.py`).
2. Relabel `"95% confidence interval"` in `vision/predictive_ai.py` / Stage 5.4 docs as a `"heuristic prediction band"` until held-out time-series coverage is measured.
3. Explicitly note in Stage 5.2/5.7 academic documentation that `count_mae_vs_baseline` measures cross-model consistency against `YOLOv8n-PyTorch`, not human-annotated ground-truth MAE.

---

## 5. Final Acceptance Conclusion

- **Software & Platform Integration:** **TECHNICALLY ACCEPTED** — All 104 backend/system tests, 10 privacy tests, 5 frontend Vitest tests, production build, and live server checks pass with zero critical/high security or privacy defects.
- **Research-Grade Validation:** **PARTIALLY ACCEPTED** — Reproducible scripts, ablations, CSV/JSON/figure artifacts, and sample-video benchmarks are in place, **but formal ground-truth dataset validation (`ShanghaiTech`, `MOT20`) and physical multi-camera RTSP/USB benchmarks remain required before claiming journal-grade empirical accuracy**.
