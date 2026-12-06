# Stage 10.7 — Prioritized Experimental Evidence Gap Analysis

| Priority | Experiment | RQ & Hypothesis | Dataset & Licence | Required Annotations / Metrics | CPU Feasibility (₹0, i7-1360P) |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **Critical** | **MOT17 Tracking Eval** | Does live ByteTrack achieve competitive IDF1/HOTA without Re-ID? | `MOT17` (`5.86 GB`, CC BY-NC-SA 3.0) | `gt.txt` IDs; HOTA, IDF1, MOTA, IDSW, FPS | **Feasible** (2–3h CPU run on train/val sequences; offline download needed) |
| **Critical** | **Human-Labelled Crowd-Risk Scenarios** | Does ATZRI reduce false alarms & detect counterflow/bottlenecks vs occupancy-only on real video? | Public pedestrian clips (e.g., PETS2009 / UMN / Mall) | 2-annotator segment labels + Cohen's κ; F1, delay, FP rate | **Feasible** (~1–2 days manual annotation + 30m CPU run) |
| **High** | **Larger Detection Benchmark** | How much does YOLOv8n recall drop under dense occlusion? | `CrowdHuman` (~15 GB, research) or `COCO val2017` (`1 GB`, CC BY 4.0) | Person boxes; AP50, mAP50–95, Recall by density | **Feasible** (requires stable download window) |
| **High** | **ATZRI Weight Sensitivity** | How sensitive is ATZRI to `±20%` weight perturbations & `ema_alpha`? | Existing synthetic + labelled clips | Rank correlation, level-flip rate | **Feasible** (< 5 min CPU) |
| **Optional** | **Predictive Baseline Replacement** | Does 10-step linear trend / Holt-Winters beat `PredictiveCongestionEngine` on real `OccupancySnapshot` logs? | Real venue logs (if collected) | MAE, RMSE, conformal 90% coverage | **Feasible** (< 5 min CPU) |
| **Not Feasible Currently** | **Dense Crowd Counting (CSRNet/DM-Count)** | Can CPU run real-time multi-stream density maps? | `ShanghaiTech` (~333 MB) / `UCF-QNRF` (`4.3 GB`) | Head points; MAE, RMSE, FPS | **Infeasible for real-time multi-cam CPU** (~200–450 ms/frame without GPU) |
