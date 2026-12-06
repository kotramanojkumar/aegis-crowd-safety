# Stage 8.1 — Dataset Acquisition & Suitability Report

**Environment:** Disk free: `105.9 GB`, CPU-only Intel Core i7-1360P (`15.65 GB` RAM).

| Dataset | Official Source | License | Format & Size | Local Status & Decision | Citation |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **COCO128 (Person Subset)** | `github.com/ultralytics/assets/releases/download/v0.0.0/coco128.zip` | CC BY 4.0 | YOLO `.txt` boxes; `6.98 MB` (`128` imgs, `61` person-pos, `254` GT boxes) | **Downloaded** (`data/datasets/coco128`) for Stage 8.2 & 8.4 | Lin et al., ECCV 2014 |
| **CrowdHuman** | `crowdhuman.org` | Academic research | `.odgt` boxes; ~15 GB | Not downloaded (multi-GB / registration) | Shao et al., arXiv 2018 |
| **MOT17** | `motchallenge.net/data/MOT17.zip` | CC BY-NC-SA 3.0 | `gt.txt` IDs+boxes; `5.86 GB` | Not downloaded (multi-GB download) | Milan et al., arXiv 2016 |
| **MOT20** | `motchallenge.net/data/MOT20.zip` | CC BY-NC-SA 3.0 | `gt.txt` IDs+boxes; `5.03 GB` | Not downloaded (multi-GB download) | Dendorfer et al., arXiv 2020 |
| **ShanghaiTech** | Academic release | Academic / Research | `.mat` head points; ~333 MB | Not downloaded (no density-map model) | Zhang et al., CVPR 2016 |
| **UCF-QNRF / WorldExpo'10** | Academic release | Academic / Non-commercial | `.mat` points; ~4.3+ GB | Not downloaded | Idrees et al., ECCV 2018; Zhang et al., CVPR 2015 |

**Scope Note:** `COCO128` is a 128-image COCO2017 subset; results are reported strictly as `COCO128` subset metrics and never extrapolated to full COCO val2017 or CrowdHuman.
