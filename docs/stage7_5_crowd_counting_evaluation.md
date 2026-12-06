# Stage 7.5 — Crowd Counting & Density-Estimation Feasibility Report

**Objective:** Assess whether a dedicated density-map crowd-counting model exists in CrowdGuard AI and evaluate CPU feasibility without fabricating an unverified model.

---

## 1. Implementation & Feasibility Assessment
- **Current State:** **NOT IMPLEMENTED.** CrowdGuard AI estimates zone density (`occupancy / area_sqm` in `vision/predictive_ai.py:AdvancedDensityEstimator` and `vision/analytics.py`) from YOLOv8n + ByteTrack person detections. No CSRNet, MCNN, or DM-Count density-map model or pretrained weights exist in `models/` or `vision/`.
- **CPU Feasibility Analysis (Intel Core i7-1360P, No CUDA):**
  - **CSRNet (VGG-16 frontend):** ~16.3M parameters; estimated ~200–450 ms/frame on CPU at `640x360`, which would reduce multi-camera throughput below 3 FPS per stream and exceed the `120 ms` adaptive-degradation threshold.
  - **MCNN / Lightweight Mobile-Count:** Smaller (~0.13M–2M params), but lacks bundled Apache/MIT pretrained weights in this repo and requires ShanghaiTech/UCF-QNRF ground-truth evaluation.
- **Counting Ground-Truth Metrics (MAE / RMSE):** **NOT EVALUATED** (no density-map model and no downloaded ShanghaiTech/UCF-QNRF annotations).
