# Stage 7.7 — Predictive AI Evaluation Report

**Objective:** Evaluate `PredictiveCongestionEngine` (`horizons_min=(1, 3, 5)`) chronologically against Persistence and 5-Step Moving Average baselines without future-data leakage.  
**Command:** `.\.venv\Scripts\python.exe experiments/stage7/run_stage7_6_7_atzri_pred.py`  
**Result Artifacts:** `experiments/stage7/stage7_6_7_results.json`, `docs/figures/stage7_predictive_baselines.png`

---

## 1. Chronological Held-Out Results (`45`-step synthetic series: `15` warmup, `29` held-out steps)

| Model / Baseline | MAE (persons) | RMSE (persons) | Heuristic Band Coverage | Notes |
| :--- | :---: | :---: | :---: | :--- |
| **PredictiveCongestionEngine** (1-min horizon) | **2.103** | 2.748 | **82.8%** (`0.828`) | Lowest MAE; `heuristic_uncertainty_band` is NOT a 95% CI |
| **Persistence Baseline** (`pred = current`) | 2.276 | **2.491** | N/A | Slightly lower RMSE at sharp slope reversals |
| **5-Step Moving Average** | 4.345 | 4.742 | N/A | Lags behind ramps and decays |

## 2. Insufficient-Data Guard & Limitations
- Verified `< 5` samples returns `status="insufficient_data"` with `predicted_occupancy=None` and `heuristic_uncertainty_band=None`.
- Empirical coverage (`82.8%`) confirms why the uncertainty output is strictly labelled `heuristic_uncertainty_band` (`residual_rmse_heuristic`).
- **Limitation:** Evaluated on a synthetic 45-step occupancy trajectory; real-venue held-out predictive calibration remains **NOT TESTED**.
