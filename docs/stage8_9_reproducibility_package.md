# Stage 8.9 — Reproducible Experiment Package

All Stage 7 and Stage 8 experiments are self-contained and reproducible from saved configurations and scripts:
- **Baseline Config:** `experiments/stage7/reproducibility_config.json`
- **Dataset Manifest & Local Subset:** `docs/dataset_manifest.json`, `data/datasets/coco128/`
- **Evaluation Scripts:**
  - `experiments/stage7/run_stage7_1_physical_camera.py`
  - `experiments/stage7/run_stage7_3_4_det_track.py`
  - `experiments/stage7/run_stage7_6_7_atzri_pred.py`
  - `experiments/stage7/run_stage7_8_9_scale_e2e.py`
  - `experiments/stage8/run_stage8_2_4_8_coco128.py`
  - `experiments/stage8/run_stage8_6_7_stats_pred.py`
- **Plot Generators:** `experiments/stage7/plot_stage7_charts.py`, `experiments/stage8/plot_stage8_charts.py` -> `docs/figures/*.png`
- **Saved CSV/JSON Outputs:** `experiments/stage7/*.{json,csv}`, `experiments/stage8/*.{json,csv}`.
