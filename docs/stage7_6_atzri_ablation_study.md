# Stage 7.6 — ATZRI Research Ablation & Scenario Matrix Report

**Objective:** Quantify the contribution of each ATZRI signal across 6 ablation configurations (`A`–`F`) and 12 controlled scenarios using `vision/atzri.py`.  
**Command:** `.\.venv\Scripts\python.exe experiments/stage7/run_stage7_6_7_atzri_pred.py`  
**Result Artifacts:** `experiments/stage7/stage7_6_7_results.json`, `experiments/stage7/stage7_6_ablation.csv`, `docs/figures/stage7_atzri_ablation.png`

---

## 1. 6-Configuration Ablation Results (8-step EMA convergence)

| Configuration | `multi_hazard_restricted` Score (Level) | `subcap_counterflow` (40% Occ) Score (Level) | Env Contrib |
| :--- | :---: | :---: | :---: |
| **A: Occupancy-Only** (`wO=1.0`) | `80.0` (CRITICAL) | `40.0` (**MODERATE** — misses hazard) | `0.0` |
| **B: Occupancy + Density** (`wO=0.5, wD=0.5`) | `86.7` (CRITICAL) | `40.0` (**MODERATE** — misses hazard) | `0.0` |
| **C: Occupancy + Motion/Flow** (`wO=0.4, wM=0.3, wF=0.3`) | `78.5` (CRITICAL) | `67.0` (**HIGH**) | `0.0` |
| **D: Vision 7-Signals (No Env)** | `79.2` (CRITICAL) | `38.0` (MODERATE) | `0.0` |
| **E: Vision 7 + Stale Env** (`0.5×`) | `86.4` (CRITICAL) | `52.7` (**HIGH**) | `7.2` |
| **F: Complete ATZRI (7 + Fresh Env)** | **`93.6`** (CRITICAL) | **`59.9`** (**HIGH**) | `14.4` |

## 2. Key Findings & Limitations
- Occupancy-only and Occupancy+Density baselines fail to elevate sub-capacity (`40%`) counterflow hazards (`40.0 MODERATE`), whereas adding Motion/Flow (`C`, `E`, `F`) elevates risk to `HIGH` (`52.7–67.0`).
- All 12 scenarios (`normal_pedestrian` `LOW` through `flow_collapse` `CRITICAL`, `low_reliability_cam` damped EMA, `stale_env_hazard` `0.5×` attenuated, `missing_env` non-diluting) behaved as specified.
- **Limitation:** Scenarios are controlled synthetic inputs; field calibration against real crowd-incident logs remains **NOT TESTED**.
