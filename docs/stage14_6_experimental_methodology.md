# Stage 14.6 — Consolidated Experimental Methodology

**Date:** 2026-12-06

---

## 1. Evidence Category Separation

| Category | Experiment / Dataset | Scope & Limitations |
|---|---|---|
| **Real Dataset Evaluation** | **A. Detection:** `COCO128` (`126` strictly paired images, `254` GT person boxes, Stage 9) | Measures YOLOv8n PyTorch/ONNX precision, recall, F1, AP50, mAP50–95, and counting MAE/RMSE; small-dataset limitation (`126` images, non-crowded general scenes). |
| **Benchmark Feasibility** | **B. Tracking:** `MOT17` (`MOT17.zip` = `5.86 GB`, Stage 11.1) | Individual sequence archives return `HTTP 404`; `motmetrics`/`scipy` not installed. **Marked `NOT EVALUATED`** — zero MOTA/IDF1/HOTA claims. |
| **Local Sample Video** | **C2. Human-Labelled Video:** `demo_crowd.mp4` & `crossing_test.mp4` (`9` `1.0 s` windows, `135` frames, Stage 11.3) | `demo.mp4` excluded as exact SHA-256 duplicate (`e725a3e1...`). Single annotator ($\kappa$ N/A); `0` positive hazard clips (`sensitivity = NOT EVALUATED`, `specificity = 1.0000`). |
| **Synthetic / Simulation** | **C1. ATZRI Ablation:** `7` configs (`A–G`) × `10` deterministic scenarios (`400` steps/cfg, Stage 11.2)<br>**E. EMA Simulation:** `5` `alpha` settings across step/ramp/recovery/noise (Stage 12.5) | Stage 11.2 labels are algorithm-coupled (controlled mechanistic ablation only, not real-world ground truth). |
| **Hardware Benchmark** | **D. CPU Performance:** `5` trials/cfg (`PyTorch N=1,2,4,6` + `ONNX N=1`, `1.0 s` warmup, `5.0 s` window, RAM-preloaded `demo_crowd.mp4`, Stage 11.4) | Measures aggregate/per-cam FPS, `p50/p95/p99` in-slot latency, CPU%, peak RSS, skips, drops, timeouts, starvation, cleanup. |
| **Software & Privacy Tests** | **F. Privacy & Regression:** `pytest` (`116 passed`), Vitest (`5 passed`), `vite build`, source + `data/` FS scan (Stages 11.7, 12.6, 13.9) | Verifies functional correctness, RBAC/isolation, zero biometrics, and zero runtime disk media persistence. |
