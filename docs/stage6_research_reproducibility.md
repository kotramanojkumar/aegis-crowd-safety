# Stage 6.11 — Research Reproducibility & Experiment Validity Report

**Scope:** Re-execution and audit of `vision/evaluate_models.py` and `vision/run_stage5_experiments.py`, terminology integrity, and RQ evidence inventory.  
**Environment:** Python 3.14.0, `samples/demo_crowd.mp4`, `models/person-detector.pt`, `models/person-detector.onnx`.

---

## 1. Re-Run Results
- **`vision/evaluate_models.py`:** Executed cleanly; updated `docs/stage5_2_model_eval_results.json`.
  - Renamed `count_mae_vs_baseline` → **`mean_abs_count_diff_vs_yolov8n_pt`** and recorded `"evaluation_basis": "model_to_model_agreement_no_human_ground_truth"`.
  - Results (45 frames): ONNX+ByteTrack `31.20 FPS` (`mean=32.06 ms`, `p95=34.41 ms`, diff `0.022`); PyTorch+ByteTrack `26.75 FPS` (`mean=37.38 ms`, `p95=46.84 ms`); PyTorch+BoT-SORT `24.59 FPS` (`mean=40.67 ms`, `p95=46.65 ms`); HOG+SVM `6.11 FPS` (`mean=163.72 ms`, diff `2.489`).
- **`vision/run_stage5_experiments.py`:** Executed cleanly; regenerated `docs/stage5_7_experiments.json`, `docs/stage5_7_ablation.csv`, and `docs/figures/rq4_atzri_ablation.png`.
  - **RQ3 (synthetic sub-capacity counterflow):** Occupancy-only `0/10` vs Flow Intelligence `5/10`.
  - **RQ4 (synthetic multi-hazard ablation):** Full ATZRI `93.6 CRITICAL` (`cam=81.9`, `env=14.4`) vs No Env `79.2` vs Occupancy-Only `80.0`.
  - **RQ5 (alert prioritization):** Critical intrusion `100 (P1)`, Warning dwell `42 (P3)`, Info overcrowding `15 (P4)`.
- **Predictive Uncertainty Terminology:** `vision/predictive_ai.py` outputs `heuristic_uncertainty_band` (`"uncertainty_basis": "residual_rmse_heuristic"`), not a calibrated 95% CI.

---

## 2. Research Evidence Inventory & Gaps
- **Verified:** Deterministic software ablations (RQ3/RQ4/RQ5), CPU throughput/latency benchmarks (RQ1/RQ2), and model-to-model agreement.
- **Missing for Publication:** Human-annotated ground-truth datasets (bounding boxes, MOT IDF1/HOTA, ShanghaiTech/UCF-QNRF crowd-counting MAE/RMSE, and held-out predictive calibration). PaperOrchestra was not installed or run.
