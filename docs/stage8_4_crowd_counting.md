# Stage 8.4 — Crowd Counting & Density Estimation Evaluation

## 1. Detection-Based Counting on Human-Annotated `COCO128` (`128` images)
- **YOLOv8n-PyTorch (`6.39 FPS`):** `MAE = 0.586`, `RMSE = 1.466`, `Bias = -0.367` (slight undercounting in denser scenes), `Exact Match = 71.1%`.
- **YOLOv8n-ONNX (`3.29 FPS`):** `MAE = 0.570`, `RMSE = 1.417`, `Bias = -0.320`, `Exact Match = 71.1%`.
- Artifact: `experiments/stage8/stage8_coco128_per_image_pt.csv`.

## 2. Dedicated Density-Map Candidate Feasibility (`CSRNet` vs `MCNN` vs `DM-Count`)
- **Decision:** **NOT IMPLEMENTED** in Stage 8.
- **Rationale:** `CSRNet` (VGG-16, ~16.3M params) requires ~200–450 ms/frame on CPU and ShanghaiTech/UCF-QNRF datasets (~333 MB–4.3 GB) for valid evaluation; `MCNN` / `DM-Count` lack bundled Apache/MIT pretrained weights in this repository. Adding an unverified density model without ShanghaiTech/UCF-QNRF ground truth would violate experimental rigor.
