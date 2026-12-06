# Stage 7.10 — Research Results & Artifact Index

**Objective:** Index all Stage 7 reproducible configurations, raw CSV/JSON experiment outputs, and generated figures, alongside threats to validity.

---

## 1. Reproducible Experiment & Figure Index

| Artifact | Underlying Data / Config | Description |
| :--- | :--- | :--- |
| `experiments/stage7/reproducibility_config.json` | Git `e7aa2b4`, CPU/SW/ATZRI baseline | Master Stage 7 reproducibility config |
| `experiments/stage7/stage7_1_physical_results.json` | `run_stage7_1_physical_camera.py` | Physical USB (`1280x720`) + dual-stream + RTSP isolation + privacy diff |
| `experiments/stage7/stage7_3_4_results.{json,csv}` | `run_stage7_3_4_det_track.py` | YOLOv8n PyTorch/ONNX + ByteTrack/BoT-SORT multi-video latency & continuity |
| `experiments/stage7/stage7_6_7_results.json` & `stage7_6_ablation.csv` | `run_stage7_6_7_atzri_pred.py` | ATZRI 6-config ablation, 12-scenario matrix, and predictive vs baseline eval |
| `experiments/stage7/stage7_8_scalability.csv` & `stage7_8_9_results.json` | `run_stage7_8_9_scale_e2e.py` | Multi-trial `N=1,2,4,6` scalability & E2E scenarios |
| `docs/figures/stage7_atzri_ablation.png` | `stage7_6_7_results.json` | Sub-capacity counterflow ablation bar chart |
| `docs/figures/stage7_scalability_fps_latency.png` | `stage7_8_9_results.json` | Aggregate FPS & p95 latency vs `N=1..6` |
| `docs/figures/stage7_predictive_baselines.png` | `stage7_6_7_results.json` | MAE & RMSE vs Persistence and 5-Step Moving Average |

---

## 2. Threats to Validity & Limitations
- **External Validity:** Sample videos (`640x360`, 2–4 people) and synthetic ATZRI/predictive trajectories do not represent high-density stadium crushes; human-annotated benchmarks (CrowdHuman, MOT20, ShanghaiTech) are not downloaded locally.
- **Hardware Sensitivity:** CPU-only inference throughput (`~20.7 agg FPS` ceiling on i7-1360P) is sensitive to thermal throttling and background workstation load; ONNX Runtime CPU lagged PyTorch CPU under multi-video evaluation (`~6 FPS` vs `~19 FPS`).
