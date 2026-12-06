# Stage 9.2 — Larger Detection Benchmark Assessment

**Objective:** Evaluate larger human-annotated pedestrian/crowd detection benchmarks (`CrowdHuman`, `COCO val2017`) and reconcile strictly paired `COCO128` metrics.

---

## 1. Larger Dataset Acquisition Findings
- **CrowdHuman (`crowdhuman.org`):** ~15 GB, requires manual registration/external download; **NOT TESTED** in this session.
- **COCO 2017 `val2017` (`images.cocodataset.org`):** `777.8 MB` images + `241.2 MB` annotations (`1,019 MB` total, CC BY 4.0). Download was attempted and reached ~29.6 MB at ~200 KB/s (~80+ min estimated), so it was aborted to avoid stalling the session; **NOT TESTED**.

## 2. Strictly Paired `COCO128` Benchmark (`experiments/stage9/stage9_1_coco126_audit.json`)
Excluding the 2 unlabeled images (`000000000250.jpg`, `000000000508.jpg`) and 2 imageless labels (`000000000656.txt`, `000000000659.txt`) leaves **`126` strictly paired images** (`254` GT person boxes):
- **YOLOv8n-PyTorch (`models/person-detector.pt`, `conf=0.25`):**
  - `Precision=0.8019`, `Recall=0.6535`, `F1=0.7202`, `AP@0.50=0.6360`, `mAP50–95=0.4772`.
  - Density stratification: `low_1_3` (`39` imgs, `63` GT) `AP50=0.7746` vs `medium_4plus` (`22` imgs, `191` GT) `AP50=0.5878`.
  - Counting (`126` paired imgs): `MAE=0.5952`.
  - Unthrottled inference-only mean latency: **`76.06 ms` (`13.15 FPS`)**; end-to-end incl. `cv2.imread`: **`78.97 ms` (`12.66 FPS`)**.
