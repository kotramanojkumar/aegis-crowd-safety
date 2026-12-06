# Stage 6.4 — AI Model & Computer Vision Evaluation Report

**Scope:** Model inventory, comparative CPU inference benchmark (`samples/demo_crowd.mp4`, 45 frames), tracker comparison, crowd-counting check, and failure taxonomy.  
**Environment:** Windows 11, Intel Core i7-1360P (CPU), PyTorch `2.14.1+cpu` (`CUDA: False`), ONNX Runtime `1.32.0` (`CPUExecutionProvider`), OpenCV `4.14.0`, Ultralytics `8.4.185`. OpenVINO: **Not installed**.

---

## 1. Model & Dependency Inventory
- `models/person-detector.pt` (`5,613,764` bytes) — YOLOv8n PyTorch weights.
- `models/person-detector.onnx` (`10,741,398` bytes) — YOLOv8n ONNX export.
- Trackers: `bytetrack.yaml` (default), `botsort.yaml` (no-ReID).
- Dedicated density-map crowd-counting model (CSRNet/MCNN/etc.): **NOT IMPLEMENTED**.

---

## 2. Reproduced Comparative Benchmark (`vision/evaluate_models.py`, 45 frames, `samples/demo_crowd.mp4`)

| Configuration | FPS | Mean Latency (ms) | p95 Latency (ms) | Mean Detections | Unique Track IDs | ID Churn Events | RSS Delta (MB) | Mean Abs Count Diff vs YOLOv8n-PT |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **YOLOv8n-ONNX + ByteTrack** | **31.20** | **32.06** | **34.41** | 3.09 | 5 | 1 | +95.6 | 0.022 |
| **YOLOv8n-PyTorch + ByteTrack** | 26.75 | 37.38 | 46.84 | 3.07 | 4 | 1 | +165.6 | 0.000 (ref) |
| **YOLOv8n-PyTorch + BoT-SORT (no-ReID)** | 24.59 | 40.67 | 46.65 | 3.07 | 4 | 1 | +29.9 | 0.000 |
| **OpenCV HOG+SVM** | 6.11 | 163.72 | 230.85 | 0.58 | N/A | N/A | N/A | 2.489 |

---

## 3. Ground-Truth & Terminology Integrity
- **Detection Accuracy (Precision/Recall/mAP):** **NOT EVALUATED** — no human-annotated bounding-box ground truth is present in `samples/`.
- **Tracking Accuracy (IDF1/HOTA/MOTA):** **NOT EVALUATED** — no human-annotated multi-object tracking ground truth is present.
- **Crowd Counting (ShanghaiTech / UCF-QNRF MAE/RMSE):** **NOT IMPLEMENTED** (no dedicated density-map counting model in codebase).
- **Terminology Fix Applied:** Renamed `count_mae_vs_baseline` in `vision/evaluate_models.py` to `mean_abs_count_diff_vs_yolov8n_pt` with `"evaluation_basis": "model_to_model_agreement_no_human_ground_truth"`.

## 4. Documented Failure Taxonomy
- Dense occlusion & small distant pedestrians degrade YOLOv8n recall; ByteTrack loses IDs across prolonged occlusion (re-entering with a new anonymous ID); low light, motion blur, and extreme perspective distortion increase missed detections; sudden surges can saturate CPU inference slots and trigger adaptive stride skipping.
