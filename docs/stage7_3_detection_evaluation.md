# Stage 7.3 — Object Detection Evaluation Report

**Objective:** Evaluate YOLOv8n (`person-detector.pt` and `person-detector.onnx`) across repository sample videos (`conf=0.25`, `classes=[0]`, `640x360` input).  
**Command:** `.\.venv\Scripts\python.exe experiments/stage7/run_stage7_3_4_det_track.py`  
**Result Artifacts:** `experiments/stage7/stage7_3_4_results.json`, `experiments/stage7/stage7_3_4_results.csv`

---

## 1. Measured Detection & Runtime Performance (Unannotated Sample Videos)

| Video | Model + Tracker | Frames | FPS | Mean / p50 / p95 / p99 (ms) | Mean / Max Detections | Conf Median / Mean | RSS Delta (MB) |
| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: |
| `demo_crowd.mp4` | **YOLOv8n-PyTorch + ByteTrack** | 60 | **19.12** | `52.31 / 48.16 / 83.34 / 108.80` | `3.05 / 4` | `0.858 / 0.809` | `+164.33` |
| `demo_crowd.mp4` | **YOLOv8n-ONNX + ByteTrack** | 60 | `5.96` | `167.89 / 163.32 / 202.06 / 221.97` | `3.07 / 4` | `0.860 / 0.812` | `+88.10` |
| `crossing_test.mp4` | **YOLOv8n-PyTorch + ByteTrack** | 80 | **19.05** | `52.49 / 51.58 / 59.09 / 62.51` | `1.99 / 2` | `0.842 / 0.795` | `+18.31` |
| `crossing_test.mp4` | **YOLOv8n-ONNX + ByteTrack** | 80 | `6.30` | `158.83 / 158.40 / 178.99 / 185.46` | `1.99 / 2` | `0.840 / 0.797` | `+81.06` |

## 2. Ground-Truth Accuracy & Limitations
- **Precision, Recall, F1, AP50, mAP50–95:** **NOT EVALUATED** (no human-annotated bounding-box ground truth in `samples/`).
- **Backend Observation:** Under repeated multi-video execution on Windows CPU, PyTorch (`19.05–19.12 FPS`) consistently outperformed Ultralytics ONNX Runtime (`5.96–6.30 FPS`) due to ONNX CPU intra-op threading overhead, validating PyTorch (`models/person-detector.pt`) as the live default.
