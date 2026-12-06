# Stage 9.4 — Dense Crowd Counting Assessment

**Objective:** Evaluate ShanghaiTech Part A/B availability and document detection-based counting vs density-map regression.  
**Check:** Public GitHub mirror `desenzhou/ShanghaiTechDataset` contained only `0.0 MB` link metadata (no `.mat`/`.jpg` dataset files).  
**Status:**
- **Dedicated Density-Map Model (CSRNet/MCNN):** **NOT IMPLEMENTED** (no ShanghaiTech/UCF-QNRF point annotations locally; VGG-16 CSRNet CPU latency ~200–450 ms/frame).
- **Detection-Based Counting Ground Truth:** Verified on `COCO128` (`MAE=0.586`, `RMSE=1.466` PyTorch; `MAE=0.570`, `RMSE=1.417` ONNX) and expanded to `COCO val2017` in Stage 9.2 (`stage9_2_large_detection_benchmark.md`). Note that bounding-box detection counting differs fundamentally from density-map regression and undercounts under heavy occlusion (`Bias=-0.367` on `COCO128`).
