# CROWDGUARD AI — STAGE 8 FINAL RESEARCH REPORT

**Date:** 2026-12-06  
**Hardware:** Intel Core i7-1360P (12C/16T, `15.65 GB` RAM, Intel Iris Xe, CPU-only PyTorch `2.14.1+cpu`, ONNX Runtime `1.32.0`, OpenCV `4.14.0`, Ultralytics `8.4.185`).

---

## 1. Evidence Classification

### A. Ground-Truth-Backed Results (`COCO128`, `128` images, `254` GT person boxes)
- **YOLOv8n-PyTorch (`6.39 FPS`, `156.41 ms` mean):** `Precision=0.8019`, `Recall=0.6535`, `F1=0.7202`, `AP@0.50=0.6360`, `mAP50–95=0.4772`. Density stratification: `low_1_3` `AP50=0.7746` (`Recall=0.7778`) vs `medium_4plus` `AP50=0.5878` (`Recall=0.6126`). Counting: `MAE=0.586`, `RMSE=1.466`, `Bias=-0.367`, `Exact=71.1%`.
- **YOLOv8n-ONNX (`3.29 FPS`, `303.81 ms` mean):** `AP@0.50=0.6497`, `mAP50–95=0.4840`, Counting `MAE=0.570`, `RMSE=1.417` (**1.94× slower** than PyTorch CPU).

### B. Synthetic & Held-Out Benchmark Results
- **ATZRI 6-Config Ablation (Stage 7.6/8.5):** Complete ATZRI (`59.9 HIGH`) and Motion/Flow (`67.0 HIGH`) detect sub-capacity (`40%`) counterflow missed by Occupancy-only (`40.0 MODERATE`).
- **Predictive AI (`152` held-out steps, Stage 8.6 — Negative Result):** `PredictiveCongestionEngine` (`MAE=2.099 / 4.454 / 6.987` at `1 / 3 / 5` min) **underperformed** `10-Step Linear Trend` (`1.724 / 2.835 / 4.427`) and `Persistence` (`1.901 / 3.612 / 5.329`). `heuristic_uncertainty_band` empirical coverage dropped from `93.4%` (`1-min`) -> `73.0%` (`3-min`) -> `55.9%` (`5-min`), confirming it is not a calibrated 95% CI.
- **Statistical Reliability (`n=5` trials, Stage 8.7):** `N=1` (`4.46 ± 0.65` FPS), `N=2` (`6.72 ± 0.11` FPS), `N=4` (`10.60 ± 0.45` FPS), `0` drops across all 15 runs.

### C. Physical Camera Observations & Model-to-Model Comparisons
- **Physical USB Webcam (`index 0`, `1280x720`):** `14.1 FPS`, `0` drops, `0` false alerts in empty room; dual-stream (`1` USB + `1` file + `1` unreachable RTSP) `21.2 agg FPS`.
- **Model-to-Model (`samples/demo_crowd.mp4`, `crossing_test.mp4`):** PyTorch+ByteTrack (`19.05–19.12 FPS`) vs BoT-SORT (`16.39–17.55 FPS`) vs ONNX+ByteTrack (`5.96–6.30 FPS`).

### D. Unvalidated Hypotheses / Not Tested
- **Tracking Ground Truth (HOTA, IDF1, MOTA):** **NOT TESTED** (`MOT17`/`MOT20` 5–6 GB archives not downloaded).
- **Dense Crowd Counting (ShanghaiTech / UCF-QNRF MAE/RMSE):** **NOT IMPLEMENTED / NOT TESTED**.
- **Real-World Emergency / Stampede Prediction:** **NOT VALIDATED** (synthetic hazard scenarios only).

---

## 2. Research Contribution Assessment
- **What is Novel:** Privacy-by-architecture (RAM-only 60-frame ring buffer, zero disk media, camera-scoped ByteTrack) integrated with an explainable 7+1 temporal + non-double-counted environmental risk engine (ATZRI) and bounded anti-starvation CPU scheduler.
- **Experimentally Supported:** PyTorch CPU superiority over ONNX CPU (`1.94×–3.1×` faster at equivalent accuracy), zero-drop bounded scheduling under load, density-dependent recall drop (`77.8% -> 61.3%` on COCO128), and ATZRI sub-capacity counterflow sensitivity on synthetic benchmarks.
- **Not Supported:** Claiming `PredictiveCongestionEngine` outperforms simple linear/persistence baselines, claiming calibrated 95% forecast intervals, or claiming dense-crowd / MOT20 tracking accuracy.
- **Suitable for a Research Paper:** System architecture, privacy verification, COCO128 detection/counting trade-offs, CPU scalability/scheduler reliability, and transparent synthetic ATZRI ablations (with explicit scope boundaries).

---

## 3. Final Verdict
**RESEARCH EVIDENCE PARTIAL**

**Justification:** CrowdGuard AI now has verified ground-truth detection/counting evidence (`COCO128`, 254 GT boxes), multi-trial CPU statistical reliability (`n=5`), physical USB + dual-stream measurements, and honest baseline comparisons (including negative predictive-AI results). However, ground-truth multi-object tracking (`MOT17/20`), dense-crowd counting (`ShanghaiTech/UCF-QNRF`), and real-incident ATZRI validation remain untested.

---

## 4. Stage 8 Report Index
1. `docs/stage8_1_dataset_acquisition.md`
2. `docs/stage8_2_detection_ground_truth.md`
3. `docs/stage8_3_tracking_ground_truth.md`
4. `docs/stage8_4_crowd_counting.md`
5. `docs/stage8_5_atzri_research_validation.md`
6. `docs/stage8_6_predictive_validation.md`
7. `docs/stage8_7_statistical_analysis.md`
8. `docs/stage8_8_model_tradeoffs.md`
9. `docs/stage8_9_reproducibility_package.md`
10. `docs/stage8_10_final_regression.md`
11. `docs/CROWDGUARD_STAGE8_FINAL_RESEARCH_REPORT.md`
