# Reproducibility & Verification Commands (Frozen)

- **Seeds & Config:** `experiments/stage11/stage11_0_config.json` (`seed=42`, SHA-256 digests for `person-detector.pt`, `person-detector.onnx`, `demo_crowd.mp4`, `crossing_test.mp4`).
- **Stage 11 Scripts:** `run_stage11_2_atzri_ablation.py`, `run_stage11_3_video_eval.py`, `run_stage11_4_cpu_benchmarks.py`, `generate_stage11_plots_and_stats.py`.
- **Stage 12 Audit Scripts:** `audit_12_1_atzri_math.py`, `audit_12_3_recompute_stats.py`, `audit_12_5_ema_simulation.py`.
- **Regression Suite:**
  - `.\.venv\Scripts\python.exe -m pytest tests/backend tests/test_system.py -q` (`116 passed, 0 failed`)
  - `cd frontend; npm run build; npx vitest run` (`5 passed, 0 failed`)
