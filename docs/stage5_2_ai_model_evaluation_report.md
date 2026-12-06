# CROWDGUARD AI — STAGE 5.2: AI MODEL EVALUATION AND SELECTION REPORT

**Evaluation Script:** `vision/evaluate_models.py`  
**Results Artifact:** `docs/stage5_2_model_eval_results.json`  
**Dataset Manifest:** `docs/dataset_manifest.json`

---

## 1. Experimental Setup & Reproducibility

- **Hardware:** Intel Core i7-1360P (12c/16t), `15.65 GB` RAM, Windows 11, CPU-only
- **Input:** `samples/demo_crowd.mp4` (`45` frames, `640×360`, `classes=[0]`, `conf=0.25`)
- **Privacy Constraint:** Zero biometric embeddings, zero Re-ID (`BoT-SORT` evaluated strictly with default `with_reid: False`), temporary camera-scoped integer track IDs only.

---

## 2. Detector & Tracker Benchmark Results (Measured)

| Configuration | FPS | Mean Latency (ms) | p95 Latency (ms) | Mean Count | Unique IDs | ID Churn Events | MAE vs Baseline |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **YOLOv8n-PyTorch + ByteTrack (Baseline)** | **`24.05`** | **`41.58`** | **`46.04`** | `3.07` | `4` | `1` | `0.000` |
| **YOLOv8n-ONNX + ByteTrack** | `6.76` | `148.03` | `165.76` | `3.09` | `5` | `1` | `0.022` |
| **YOLOv8n-PyTorch + BoT-SORT (no-ReID)** | `18.23` | `54.85` | `71.81` | `3.07` | `4` | `1` | `0.000` |
| **OpenCV HOG+SVM (Classical Baseline)** | `3.86` | `258.96` | `390.34` | `0.58` | — | — | `2.489` |

---

## 3. Crowd Counting, Density Estimation & Dataset Availability

- **Detection vs. Density-Map Models (CSRNet / DM-Count / MCNN):**
  - Pretrained CSRNet/DM-Count weights and public dense-crowd ground-truth datasets (`ShanghaiTech`, `UCF-QNRF`, `JHU-CROWD++`, `NWPU-Crowd`, `MOT17/MOT20`) are **not** bundled in this repository (`docs/dataset_manifest.json`, `local_status: "not_downloaded"`).
  - Per project rules, no accuracy or hybrid-counting superiority is claimed without ground-truth dataset evaluation.
  - `AdvancedDensityEstimator` (`vision/predictive_ai.py`) provides calibrated area-based density (`occupancy / area_sqm`) with explicit camera-quality uncertainty bounds and refuses to fabricate physical density on uncalibrated zones (`is_calibrated=False`).

---

## 4. Final Model & Tracker Selection Rationale

1. **Selected Primary Detector & Tracker:** **`YOLOv8n-PyTorch (models/person-detector.pt)` + `ByteTrack`**
   - Highest end-to-end tracking throughput (`24.05 FPS`, `41.58 ms` mean latency) — `3.56×` faster than ONNX under Ultralytics `.track()` and `1.32×` faster than BoT-SORT (which adds GMC overhead without reducing ID churn on static cameras).
   - `6.2×` faster and dramatically more accurate than classical OpenCV HOG+SVM (`MAE=2.489` under-counting).
2. **Fallback Configuration:** `CS_INFERENCE_BACKEND=onnx` (`models/person-detector.onnx`) remains available as a tested fallback.
3. **Limitations:** Unannotated local sample videos only permit cross-model consistency, latency, and track-churn evaluation; formal mAP, IDF1, HOTA, and dense-occlusion MAE require downloading the external datasets listed in `docs/dataset_manifest.json`.
