# Stage 8.2 — Ground-Truth Detection Evaluation (`COCO128` Person Class)

**Command:** `.\.venv\Scripts\python.exe experiments/stage8/run_stage8_2_4_8_coco128.py`  
**Config:** `conf=0.25`, `IoU=0.50` (and `0.50:0.05:0.95` for mAP50–95), `classes=[0]` (person), `imgsz=640`, CPU-only.  
**Artifacts:** `experiments/stage8/stage8_2_4_8_coco128_results.json`, `docs/figures/stage8_coco128_detection_ap.png`.

---

## 1. Overall & Density-Stratified Ground-Truth Metrics (`128` images, `254` GT person boxes)

| Model | Subset | Images (GT) | TP / FP / FN | Precision | Recall | F1 | AP@0.50 | mAP50–95 | Mean Lat (ms) | FPS |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **YOLOv8n-PyTorch** | **Overall** | 128 (254) | `166 / 41 / 88` | **0.8019** | 0.6535 | 0.7202 | 0.6360 | 0.4772 | **156.41** | **6.39** |
| **YOLOv8n-PyTorch** | `empty_0` | 67 (0) | `0 / 3 / 0` | — | — | — | — | — | — | — |
| **YOLOv8n-PyTorch** | `low_1_3` | 39 (63) | `49 / 6 / 14` | 0.8909 | 0.7778 | 0.8305 | **0.7746** | — | — | — |
| **YOLOv8n-PyTorch** | `medium_4plus` | 22 (191) | `117 / 32 / 74` | 0.7852 | 0.6126 | 0.6882 | 0.5878 | — | — | — |
| **YOLOv8n-ONNX** | **Overall** | 128 (254) | `170 / 43 / 84` | 0.7981 | **0.6693** | **0.7281** | **0.6497** | **0.4840** | 303.81 | 3.29 |
| **YOLOv8n-ONNX** | `empty_0` | 67 (0) | `0 / 1 / 0` | — | — | — | — | — | — | — |
| **YOLOv8n-ONNX** | `low_1_3` | 39 (63) | `49 / 6 / 14` | 0.8909 | 0.7778 | 0.8305 | 0.7739 | — | — | — |
| **YOLOv8n-ONNX** | `medium_4plus` | 22 (191) | `121 / 36 / 70` | 0.7707 | 0.6335 | 0.6954 | 0.6057 | — | — | — |

## 2. Key Observations
- Recall drops from `0.7778` in sparse scenes (`1–3` people) to `0.6126–0.6335` in denser/occluded scenes (`4+` people).
- PyTorch CPU (`6.39 FPS`) is **1.94× faster** than ONNX Runtime CPU (`3.29 FPS`) on variable-resolution COCO128 images, with comparable accuracy (`AP50` `0.6360` vs `0.6497`).
