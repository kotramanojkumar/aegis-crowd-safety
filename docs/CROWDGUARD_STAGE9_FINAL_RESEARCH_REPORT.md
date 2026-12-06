# CROWDGUARD AI — STAGE 9 FINAL RESEARCH REPORT

**Date:** 2026-12-06  
**Hardware:** Intel Core i7-1360P (12C/16T, `15.65 GB` RAM, Intel Iris Xe, CPU-only PyTorch `2.14.1+cpu`, ONNX Runtime `1.32.0`, OpenCV `4.14.0`, Ultralytics `8.4.185`).

---

## 1. Evidence Classification Summary

| Domain | Classification | Verified Findings & Metrics |
| :--- | :--- | :--- |
| **Detection (`COCO128` paired `126` imgs / `254` GT boxes)** | **Ground-truth-backed** | `YOLOv8n-PyTorch`: `P=0.8019`, `R=0.6535`, `F1=0.7202`, `AP50=0.6360`, `mAP50–95=0.4772`, `13.15 FPS` (`76.06 ms` unthrottled inf-only; `6.39 FPS` under sustained batch). `254` vs `261` discrepancy resolved (`000000000659.txt` 7 boxes has no image; 2 unlabeled images have 0 preds). |
| **Larger Detection (`CrowdHuman`, `COCO val2017`)** | **Not evaluated** | `CrowdHuman` (~15 GB, registration) & `COCO val2017` (`1,019 MB`, ~200 KB/s = ~80 min) not acquired. |
| **Tracking (`MOT17`)** | **Not evaluated** | `MOT17.zip` (`5.86 GB`, CC BY-NC-SA 3.0) not downloaded; HOTA/IDF1/MOTA unmeasured. |
| **Sample-Video Tracker Continuity** | **Model-to-model / Unannotated** | `ByteTrack` (`19.05–19.12 FPS`) vs `BoT-SORT` (`16.39–17.55 FPS`) on `demo_crowd.mp4` & `crossing_test.mp4`. |
| **Crowd Counting** | **Ground-truth-backed (`COCO128`) / Not implemented (Density Map)** | `YOLOv8n-PyTorch` `MAE=0.5952` (`126` paired imgs); `CSRNet`/`MCNN` not implemented (`ShanghaiTech` GitHub mirror link-only `0 MB`). |
| **ATZRI Low-Density Video Eval** | **Human-labelled scenario** | `0` false `HIGH`/`CRITICAL` frames on `demo_crowd.mp4` (`normal_corridor_movement`) & `crossing_test.mp4` (`opposing_crossing_not_emergency`). |
| **ATZRI Hazard Ablation** | **Synthetic experiment** | Complete ATZRI (`59.9 HIGH`) & Motion/Flow (`67.0 HIGH`) detect sub-capacity (`40%`) counterflow missed by Occupancy-only (`40.0 MODERATE`). |
| **Predictive AI (`112` untouched test steps)** | **Synthetic experiment (Negative Result)** | `PredictiveCongestionEngine` (`MAE 2.295 / 4.982 / 8.062` at `1/3/5` min) **underperformed** `10-Step Linear Trend` (`1.966 / 3.140 / 5.214`) & `Persistence` (`2.071 / 3.830 / 5.723`); recommend retaining linear-trend/persistence baseline. |
| **Physical Camera** | **Physical camera observation** | Single USB webcam (`1280x720`): `14.1 FPS`, `0` drops; dual-stream (`1` USB + `1` file): `21.2 agg FPS`. |
| **Platform & Privacy Regressions** | **Software-level verification** | `113/113` pytest, `5/5` Vitest, `tsc -b && vite build` (`462.35 kB`), `new_files_in_data=[]`. |

---

## 2. Final Research Validation Verdict

**RESEARCH EVIDENCE PARTIAL**

**Justification:** Stage 9 resolved the `COCO128` `254` vs `261` discrepancy, reconciled CPU FPS variance, confirmed ATZRI's zero-false-alarm behavior on low-density human-labelled videos, and documented an honest negative result on `PredictiveCongestionEngine` using an untouched `112`-step chronological test split. However, large-scale crowd detection (`CrowdHuman`/`COCO val2017`), ground-truth tracking (`MOT17`), dense-crowd point counting (`ShanghaiTech`), and real-world emergency/stampede validation remain **Not Evaluated**.

---

## 3. Stage 9 Report Index
1. `docs/stage9_1_stage8_methodology_audit.md`
2. `docs/stage9_2_large_detection_benchmark.md`
3. `docs/stage9_3_tracking_benchmark.md`
4. `docs/stage9_4_dense_crowd_counting.md`
5. `docs/stage9_5_atzri_independent_evaluation.md`
6. `docs/stage9_6_predictive_model_investigation.md`
7. `docs/stage9_7_statistical_validation.md`
8. `docs/stage9_8_research_contribution_assessment.md`
9. `docs/stage9_9_final_regression.md`
10. `docs/CROWDGUARD_STAGE9_FINAL_RESEARCH_REPORT.md`
