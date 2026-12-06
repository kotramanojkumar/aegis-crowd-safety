# CROWDGUARD AI — STAGE 5 MASTER REPORT

**Programme:** Stage 5 (5.0 – 5.8) Performance Engineering, AI Evaluation, Crowd Intelligence, ATZRI Forecasting, Emergency Response, Dashboard UX & Research Validation  
**Hardware:** Intel Core i7-1360P (12 physical / 16 logical cores), `15.65 GB` RAM, Windows 11, CPU-only (`CUDA: False`)  
**Budget:** ₹0 (100% open-source, local CPU-compatible stack)

---

## 1. Workstream Status Matrix

| Stage | Workstream | Status | Report |
| :--- | :--- | :---: | :--- |
| **5.0** | Baseline Inspection & Measurement | **PASS** | `docs/stage5_0_baseline_report.md` |
| **5.1** | Performance Engineering & Adaptive Scheduler | **PASS** (`PARTIAL` on physical cameras) | `docs/stage5_1_performance_engineering_report.md` |
| **5.2** | AI Model Evaluation & Selection | **PASS** (`PARTIAL` on external datasets) | `docs/stage5_2_ai_model_evaluation_report.md` |
| **5.3** | Advanced Crowd Intelligence | **PASS** | `docs/stage5_3_advanced_crowd_intelligence_report.md` |
| **5.4** | ATZRI Enhancement & Predictive Risk Intelligence | **PASS** | `docs/stage5_4_atzri_predictive_intelligence_report.md` |
| **5.5** | Emergency Response & Operational Intelligence | **PASS** (`Web Push: NOT IMPLEMENTED`) | `docs/stage5_5_emergency_response_intelligence_report.md` |
| **5.6** | Command Dashboard & UX Enhancement | **PASS** | `docs/stage5_6_dashboard_ux_enhancement_report.md` |
| **5.7** | Research Experimentation & Scientific Validation | **PASS** (RQ2 `PARTIAL`) | `docs/stage5_7_research_validation_report.md` |
| **5.8** | Final Integration & Acceptance Audit | **PASS** | `docs/stage5_8_final_integration_acceptance_report.md` |

---

## 2. Key Engineering & Research Outcomes

1. **Bounded Fair Multi-Camera Scheduling (`vision/scheduler.py`, `vision/pipeline.py`):**
   - `AdaptiveCameraScheduler` bounds concurrent CPU inferences (`max_concurrent=4` on 16 threads), adapts frame stride (`1 → 2 → 3`) under CPU/camera load while preserving `stride=1` for `critical`-priority cameras, keeps MJPEG streams smooth on skipped frames, and exposes `p95_inference_ms`, `queue_depth`, `dropped_frames`, `degraded_processing`, and `last_inference_at` in `/api/v1/health`.
   - On `N=2` sample-video streams (`demo_crowd.mp4`), achieved `8.1 FPS/stream` (`16.2` aggregate); on `N=4` streams, achieved `20.6` aggregate FPS while bounding CPU at `61.9%`.
2. **Evidence-Driven Model & Tracker Selection (`vision/evaluate_models.py`):**
   - Measured `YOLOv8n-PyTorch + ByteTrack` (`24.05 FPS`, `41.58 ms` mean) vs `YOLOv8n-ONNX + ByteTrack` (`6.76 FPS`), `YOLOv8n-PyTorch + BoT-SORT (no-ReID)` (`18.23 FPS`), and `OpenCV HOG+SVM` (`3.86 FPS`, `MAE=2.489`). Retained `YOLOv8n-PyTorch + ByteTrack` as primary default with ONNX fallback.
3. **Advanced Crowd Intelligence (`vision/analytics.py`, `vision_bridge.py`):**
   - Added `capacity_utilization`, `occupancy_growth_rate`, `density_trend`, `crowd_surge_detected`, `flow_collapse_detected`, tripwire `imbalance` / `congestion_flag`, `1.5s` dwell flicker grace period, `_crossed_cooldown` pruning, and explainable `scene_events` (`heuristic_evidence_score`).
4. **Forecasting & Alert Prioritization (`vision/predictive_ai.py`, `routes_alerts.py`):**
   - Guarded `PredictiveCongestionEngine` against short-history fabrication (`status="insufficient_data"` when `n < 5`), added `95%` residual-RMSE confidence intervals and `evaluate_early_warnings`.
   - Implemented transparent `compute_alert_priority` (`P1–P4`, `0–100`, explicit `priority_reasons`) and `sort_by=priority` on `GET /api/v1/alerts`.
5. **Command Dashboard (`App.tsx`, `SystemHealthPanel.tsx`, `AlertsPanel.tsx`, `AnalyticsPanel.tsx`):**
   - Added WS exponential-backoff auto-reconnect (`1s–15s`), truthful scheduler/`ADAPTIVE`/p95 metrics, alert priority badges/sorting, and analytics refresh/freshness timestamp.
6. **Research Artifacts:**
   - `docs/dataset_manifest.json`, `docs/stage5_2_model_eval_results.json`, `docs/stage5_7_experiments.json`, `docs/stage5_7_ablation.csv`, `docs/figures/rq4_atzri_ablation.png`.

---

## 3. Final Verification Totals

- **Backend & System Suite:** **`104 passed, 17 warnings in 79.16s`** (`tests/backend` + `tests/test_system.py`)
- **Zero-Persistence Privacy Suite:** **`10 passed`** (`test_privacy_zero_media.py`)
- **Frontend Production Build:** **`4.04s`** (`0` errors)
- **Frontend Vitest:** **`Test Files 2 passed (2), Tests 5 passed (5)`** (`530ms`)
- **Browser Check (`http://localhost:8080/`):** HTTP `200`, `0` console/page errors on desktop (`1280×800`) and mobile (`390×844`).

---

## 4. Remaining Limitations & Unverified Boundaries

1. **Physical USB/RTSP/ONVIF Multi-Camera Hardware (`NOT TESTED`):** All multi-stream scaling and inference measurements were executed on `samples/demo_crowd.mp4` (`640×360`), not physical RTSP/USB cameras.
2. **External Dense-Crowd Datasets & CNN Density Models (`NOT TESTED`):** `ShanghaiTech`, `UCF-QNRF`, `JHU-CROWD++`, `NWPU-Crowd`, and `MOT17/20` are not downloaded (`docs/dataset_manifest.json`), and CSRNet/DM-Count weights are not bundled.
3. **OpenVINO Runtime (`NOT TESTED`):** `openvino` Python package is not installed in `.venv`; Intel Iris Xe iGPU acceleration was not evaluated.
4. **Web Push Delivery (`NOT IMPLEMENTED`):** Subscriptions are stored, but `pywebpush` server-side delivery is unimplemented (`"delivery_implemented": false`).
