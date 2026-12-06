# CROWDGUARD AI — STAGE 7 FINAL RESEARCH & VALIDATION REPORT

**Date:** 2026-12-06  
**Baseline:** Git `main` (`e7aa2b4`), Intel Core i7-1360P (12C/16T, `15.65 GB` RAM, Intel Iris Xe, `CUDA: False`), Python `3.14.0`, PyTorch `2.14.1+cpu`, ONNX Runtime `1.32.0`, OpenCV `4.14.0`, Ultralytics `8.4.185`.

---

## 1. Four Levels of Evidence

1. **Software-Level Verification:** `113/113` backend/system pytest (`172.57s`), `5/5` Vitest (`653ms`), `tsc -b && vite build` (`3.88s`), `42/42` ORM tables synced in Alembic, bounded RTSP timeout shutdown (`< 3.5s`), E2E multi-venue/WS/incident scenarios, and zero-persistence privacy checks.
2. **Controlled Sample-Video Evaluation:** `samples/demo_crowd.mp4` (`60` frames) & `samples/crossing_test.mp4` (`80` frames): `YOLOv8n-PyTorch + ByteTrack` (`19.05–19.12 FPS`, `52.3–52.5 ms`), `YOLOv8n-ONNX + ByteTrack` (`5.96–6.30 FPS`), `BoT-SORT` (`16.39–17.55 FPS`); CPU scalability `N=1,2,4,6` (`20.6–20.7 agg FPS` at `N=4`, `20.9 agg FPS` at `N=6`).
3. **Physical Camera Evaluation:** Single USB webcam (`index 0`, `CAP_DSHOW`, `1280x720`): `14.1 FPS` (`p95: 60.11 ms`, `0` drops, `49,193` byte blurred MJPEG frame); Dual-stream (`1` physical USB + `1` simulated file + `1` unreachable RTSP): `21.2 agg FPS` (`13.1` USB + `8.1` file, `0` drops, RTSP isolated cleanly).
4. **Ground-Truth-Backed Research Evaluation:** **Incomplete / NOT TESTED** for human-annotated detection (mAP), tracking (HOTA/IDF1/MOTA), and crowd-counting (MAE/RMSE) because public annotated datasets (ShanghaiTech, UCF-QNRF, MOT17/20, CrowdHuman) are not downloaded locally.

---

## 2. Final Acceptance Matrix

| Subsystem | Result | Evidence Summary & Limitations |
| :--- | :---: | :--- |
| **Camera Ingestion** | **CONDITIONAL PASS** | File, USB `1280x720`, mobile pairing, unreachable/stalled RTSP verified; live external RTSP & ONVIF not tested |
| **Anonymous Detection & Tracking** | **CONDITIONAL PASS** | Camera-scoped YOLOv8n + ByteTrack verified (`19.1 FPS` sample, `14.1 FPS` USB); mAP/IDF1/HOTA **NOT TESTED** |
| **Occupancy Counting** | **CONDITIONAL PASS** | Deterministic entry/exit/zone counts verified; human-annotated count MAE/RMSE **NOT TESTED** |
| **Crowd Density** | **CONDITIONAL PASS** | Detection-based `occ / area_sqm` verified; dedicated density-map model (CSRNet/MCNN) **NOT IMPLEMENTED** |
| **Zones & Tripwires** | **PASS** | Polygon zones, directional tripwires, and cross-venue isolation verified |
| **ATZRI** | **PASS** | 6-config ablation (`93.6` vs `40.0` sub-capacity counterflow) & 12-scenario matrix verified (`stage7_6_ablation.csv`) |
| **Predictive AI** | **CONDITIONAL PASS** | Chronological `MAE=2.103` vs Persistence `2.276` & MA5 `4.345`; `82.8%` heuristic band coverage; real-venue data **NOT TESTED** |
| **Alerts** | **PASS** | Rule firing, P1–P4 prioritization, dedup, and WS push verified |
| **Incident Management** | **PASS** | Lifecycle creation -> transition -> resolution & audit trail verified |
| **Responder Dispatch** | **CONDITIONAL PASS** | Token/PWA API & dispatch verified; Web Push (`pywebpush`) **NOT IMPLEMENTED**; adapters in `dry_run` |
| **Multi-Venue Isolation** | **PASS** | Cross-venue camera/zone/alert/incident/WS isolation verified (`404`/`403`/`1008`) |
| **Privacy** | **PASS** | Zero disk media writes (`new_files=[]`), zero biometrics, zero person-level DB trajectories |
| **Performance** | **PASS** | Multi-trial `N=1..6` CPU benchmarks (`20.7 agg FPS` at `N=4`, `0` drops), `3.88s` Vite build (`462.35 kB`) |
| **Research Reproducibility** | **PASS** | Saved `reproducibility_config.json`, CSV/JSON outputs, and 3 data-backed figures in `docs/figures/` |

---

## 3. Final Research Validation Verdict

**CONDITIONAL RESEARCH VALIDATION**

**Justification:** CrowdGuard AI's software engineering, zero-persistence privacy, multi-venue isolation, physical single-USB + dual-stream operation, bounded CPU scalability (`N=1..6`), ATZRI multi-signal ablations, and chronological predictive-baseline comparisons are experimentally verified and reproducible (`113/113` pytest, `5/5` Vitest). Full publication-grade ground-truth accuracy validation remains conditional on offline acquisition and evaluation against human-annotated public benchmarks (CrowdHuman/MOT20/ShanghaiTech) and a multi-camera physical RTSP pilot.

---

## 4. Exact Report Paths
- `docs/stage7_0_experimental_baseline.md`
- `docs/stage7_1_physical_camera_validation.md`
- `docs/stage7_2_dataset_inventory.md`
- `docs/stage7_3_detection_evaluation.md`
- `docs/stage7_4_tracking_evaluation.md`
- `docs/stage7_5_crowd_counting_evaluation.md`
- `docs/stage7_6_atzri_ablation_study.md`
- `docs/stage7_7_predictive_ai_evaluation.md`
- `docs/stage7_8_performance_scalability.md`
- `docs/stage7_9_end_to_end_scenarios.md`
- `docs/stage7_10_research_results.md`
- `docs/stage7_11_final_regression.md`
- `docs/CROWDGUARD_STAGE7_FINAL_REPORT.md`
