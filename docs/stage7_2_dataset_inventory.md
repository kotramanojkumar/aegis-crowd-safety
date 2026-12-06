# Stage 7.2 — Public Dataset Inventory & Acquisition Assessment

**Objective:** Audit publicly available crowd detection, tracking, and counting datasets, verify licenses and disk feasibility (`105.9 GB` free), and document available ground truth.  
**Manifest:** `docs/dataset_manifest.json`

---

## 1. Dataset Inventory

| Dataset | Task | License / Terms | Est. Size / Format | Local Status | Decision |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **ShanghaiTech (Part A & B)** | Crowd counting / density maps | Academic / Research use | ~333 MB; `.mat` head points | `not_downloaded` | Deferred (no density-map model implemented) |
| **UCF-QNRF** | High-density crowd counting | Academic / Non-commercial | ~4.3 GB; `.mat` head points | `not_downloaded` | Deferred |
| **JHU-CROWD++** | Unconstrained crowd counting + weather | Research-only (registration required) | ~6 GB; `.txt` points/boxes | `not_downloaded` | Deferred (gated registration) |
| **MOT17 / MOT20** | Multi-object pedestrian tracking | CC BY-NC-SA 3.0 | ~5.0–5.5 GB; `gt.txt` | `not_downloaded` | Deferred (multi-GB download) |
| **CrowdHuman** | Dense pedestrian detection | Academic research (registration/terms) | ~15 GB; `.odgt` | `not_downloaded` | Deferred (multi-GB download) |
| **Local Sample Videos (`samples/`)** | CPU latency, throughput, tracker continuity | Bundled repository sample media | `2.53 MB` total (`demo_crowd.mp4`, `demo.mp4`, `crossing_test.mp4`) | **available** | Used for Stage 7 reproducible CPU benchmarks |

## 2. Limitations
- Because no human-annotated public benchmark is downloaded locally, Precision/Recall/mAP, IDF1/HOTA/MOTA, and crowd-counting MAE/RMSE are explicitly marked **NOT EVALUATED** rather than fabricated or replaced with model-to-model agreement.
