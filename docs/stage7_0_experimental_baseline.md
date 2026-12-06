# Stage 7.0 — Experimental Baseline & Reproducibility Report

**Objective:** Establish a verified, reproducible hardware, software, model, sample-asset, and configuration baseline before executing Stage 7 experiments.

---

## 1. Environment & Hardware Inventory
- **Git:** Branch `main`, commit `e7aa2b415284da7b9fbb74cbdb7602d450165f27` (with Stage 5–6.13 local changes).
- **CPU / RAM / GPU:** Intel Core i7-1360P (`12` physical / `16` logical cores), `15.65 GB` RAM, Intel Iris Xe Graphics (Driver `31.0.101.5186`, `CUDA: False`).
- **Software Versions:** Python `3.14.0`, Node `v24.21.0`, OpenCV `4.14.0`, PyTorch `2.14.1+cpu`, ONNX Runtime `1.32.0` (`CPUExecutionProvider`), Ultralytics `8.4.185`, SQLAlchemy `2.1.9`.

---

## 2. Models, Assets & Configuration
- **Models:** `models/person-detector.pt` (`5,613,764` bytes), `models/person-detector.onnx` (`10,741,398` bytes). Live tracker: `bytetrack.yaml`, `conf=0.25`, `classes=[0]`.
- **Sample Videos:** `samples/demo_crowd.mp4` (`640x360`, `15.0 FPS`, `60` frames), `samples/demo.mp4` (`640x360`, `15.0 FPS`, `60` frames), `samples/crossing_test.mp4` (`640x360`, `15.0 FPS`, `80` frames).
- **Physical Camera Inventory:** 1 local USB/integrated webcam detected at index `0` (`CAP_DSHOW`, `1280x720`).
- **ATZRI Config:** `wD=0.20, wO=0.18, wM=0.15, wF=0.12, wZ=0.18, wE=0.07, wP=0.10, env_weight=0.15`, `ema_alpha=0.35`, `window_size=15`, hysteresis `[22/25, 47/50, 72/75]`.
- **Reproducibility Config:** Saved at `experiments/stage7/reproducibility_config.json` (separate from `data/` runtime storage).
