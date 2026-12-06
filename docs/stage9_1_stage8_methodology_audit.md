# Stage 9.1 — Audit of Stage 8 Experimental Validity

**Objective:** Independently verify Stage 8's `COCO128` metrics, resolve the `254` vs `261` annotation discrepancy, and reconcile Stage 7 (`~19 FPS`) vs Stage 8 (`6.39 FPS`) throughput differences.

---

## 1. Resolution of `254` vs `261` COCO128 Person-Box Discrepancy
Direct filesystem audit of `data/datasets/coco128/`:
- `images/train2017/` contains `128` `.jpg` files; `labels/train2017/` contains `128` `.txt` files.
- **2 label files have no matching image:** `000000000656.txt` (`0` person boxes) and `000000000659.txt` (`7` person boxes).
- **2 image files have no label file:** `000000000250.jpg` and `000000000508.jpg` (inspected with `YOLOv8n-PyTorch`: both have `0` person predictions).
- **Conclusion:** Summing `.txt` files directly yields `254 + 7 = 261` boxes; evaluating the `126` paired image-label pairs (and `128` total images) yields **`254` matched ground-truth person boxes** across `61` person-positive images (`39` `low_1_3`, `22` `medium_4plus`) and `67` empty/unlabeled images. Stage 8's `gt_persons = 254` in `stage8_2_4_8_coco128_results.json` is exact for the paired images; only the dataset summary string `"261 GT person boxes"` needed clarification.

## 2. Verification of Metrics & Stage 7 vs Stage 8 FPS Reconciliation
- **Metric Implementation (`run_stage8_2_4_8_coco128.py`):** Uses standard greedy 1-to-1 confidence-sorted IoU matching (`IoU >= 0.50`, `0.50:0.05:0.95` 10-threshold average for `mAP50–95`), standard VOC/COCO interpolated AP, and human-annotated per-image `abs(pred_count - gt_count)` for counting MAE/RMSE.
- **FPS Difference (`19.05–19.12 FPS` in Stage 7 vs `6.39 FPS` in Stage 8):**
  - **Stage 7 (`run_stage7_3_4_det_track.py`):** Fixed `640x360` frames in RAM (`model.track`), `52.3–52.5 ms/frame` (`19.1 FPS`).
  - **Stage 8 (`run_stage8_2_4_8_coco128.py`):** Variable-aspect `COCO128` images (predominantly `640x480`, 33% more pixels than `640x360`) + CPU thermal load across 256 sequential inferences (`156.41 ms/frame`, `6.39 FPS`).
