# CROWDGUARD AI — STAGE 5.7: RESEARCH EXPERIMENTATION & SCIENTIFIC VALIDATION REPORT

**Reproducible Scripts:** `vision/benchmark_inference.py`, `vision/evaluate_models.py`, `vision/run_stage5_experiments.py`  
**Generated Artifacts:** `docs/stage5_2_model_eval_results.json`, `docs/stage5_7_experiments.json`, `docs/stage5_7_ablation.csv`, `docs/figures/rq4_atzri_ablation.png`, `docs/dataset_manifest.json`

---

## 1. Research Questions & Summary Findings

| RQ | Question | Verdict | Key Measured Evidence |
| :--- | :--- | :---: | :--- |
| **RQ1** | Does adaptive CPU inference improve real-time performance while preserving acceptable counting quality? | **PASS** | On `4` sample-video streams (`demo_crowd.mp4`), `AdaptiveCameraScheduler` (`stride=2`) capped CPU at `61.9%` (`20.6` aggregate FPS, `111.3–155.8 ms` p95), while `N=2` achieved `8.1 FPS/stream` without degradation. On single-stream `predict`, `ONNX-640` achieved `34.44 FPS` (`MAE=0.089` vs PyTorch-640 `24.53 FPS`), whereas under full `.track()` `YOLOv8n-PyTorch + ByteTrack` led at `24.05 FPS` (`41.58 ms` mean). |
| **RQ2** | Does hybrid detection and crowd-density estimation improve counting in dense and occluded scenes? | **PARTIAL** | On sparse sample video (`demo_crowd.mp4`), `YOLOv8n` (`3.07` mean count) outperformed classical `OpenCV HOG+SVM` (`0.58`, `MAE=2.489`). Dense-crowd CNN density-map weights (CSRNet/DM-Count) and public benchmarks (`ShanghaiTech`, `UCF-QNRF`, `JHU-CROWD++`, `MOT17/20`) are `not_downloaded` (`docs/dataset_manifest.json`), so dense-occlusion hybrid counting remains `NOT TESTED`. |
| **RQ3** | Does per-zone crowd-flow intelligence improve congestion/counterflow detection vs occupancy-only thresholds? | **PASS (Synthetic)** | In a controlled sub-capacity counterflow scenario (`40%` occupancy, below `75%` occupancy-only threshold), occupancy-only triggered `0/10` frames whereas `CrowdAnalyticsEngine` detected counterflow in `5/10` frames (after 3-frame persistence). |
| **RQ4** | Does ATZRI provide better risk differentiation than occupancy-only thresholds? | **PASS (Synthetic)** | On a controlled multi-hazard restricted-zone scenario (`80%` occupancy, high motion/flow anomaly, `41°C` heat index + `190` AQI), `Full ATZRI (7+Env)` scored `93.6 (CRITICAL)` vs `79.2` without environment and `80.0` for occupancy-only (which misses restricted-zone, flow, and thermal hazards). |
| **RQ5** | Does risk-aware alert prioritization improve operational response prioritization? | **PASS (Controlled)** | `compute_alert_priority` ranked an escalated restricted-zone critical intrusion (`P1`, score `100`) above medium-risk dwell (`P3`, score `42`) and low-risk info overcrowding (`P4`, score `15`) with explicit additive factor attribution. |

---

## 2. ATZRI Component Ablation (`docs/stage5_7_ablation.csv`, `docs/figures/rq4_atzri_ablation.png`)

| Configuration | Final Score | Risk Level | Camera Score | Env Contribution |
| :--- | :---: | :---: | :---: | :---: |
| `Full ATZRI (7+Env)` | `93.6` | `CRITICAL` | `81.9` | `14.4` |
| `No Density (wD=0)` | `90.1` | `CRITICAL` | `79.1` | `14.4` |
| `No Occupancy (wO=0)` | `93.4` | `CRITICAL` | `82.3` | `14.4` |
| `No Motion (wM=0)` | `94.4` | `CRITICAL` | `83.1` | `14.4` |
| `No Flow (wF=0)` | `93.5` | `CRITICAL` | `82.2` | `14.4` |
| `No Environment (env=missing)` | `79.2` | `CRITICAL` | `81.9` | `0.0` |
| `Occupancy-Only Baseline` | `80.0` | `CRITICAL` | `80.0` | `0.0` |

---

## 3. Limitations, Threats to Validity & Future Work

- **Internal Validity:** RQ3–RQ5 evaluate controlled synthetic/deterministic scenarios rather than real-world multi-camera incident logs.
- **External Validity:** Public dense-crowd datasets (`ShanghaiTech`, `UCF-QNRF`, `MOT20`) are not bundled (`docs/dataset_manifest.json`); physical RTSP/USB multi-camera hardware was not attached.
- **Future Work:** Download `ShanghaiTech` Part A/B and `MOT20` for ground-truth mAP/MAE/IDF1/HOTA benchmarking, evaluate OpenVINO on Intel Iris Xe once `openvino` runtime is installed, and calibrate ATZRI weights against historical venue incident outcomes.
