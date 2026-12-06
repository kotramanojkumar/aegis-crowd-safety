# Stage 9.6 — Predictive AI Negative Result Investigation

**Command:** `.\.venv\Scripts\python.exe experiments/stage9/run_stage9_5_6.py`  
**Artifact:** `experiments/stage9/stage9_5_6_results.json`

---

## 1. Root Cause Analysis (`vision/predictive_ai.py:114-146`)
Inspection confirms two structural causes for `PredictiveCongestionEngine` underperforming simple baselines:
1. `slope_per_step` is computed from only the last `min(5, n)` points, making it sensitive to 1-step noise.
2. `flow_pressure = (obs.inflow - obs.outflow) / max(1, obs.capacity) * 2.0` is added **on top of** `slope_per_step * (h * 1.5)`, double-counting momentum and over-extrapolating near peaks/troughs.

## 2. Untouched Chronological Test Split (`250`-step series, `0..129` train/val, `130..249` untouched test = `112` steps)

| Horizon | `PredictiveCongestionEngine` MAE (RMSE) | `Persistence` MAE (RMSE) | `5-Step MA` MAE (RMSE) | `10-Step Linear Trend` MAE (RMSE) | `Pred` Heuristic Band Coverage |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **1 min** | `2.295 (2.920)` | `2.071 (2.656)` | `3.055 (3.573)` | **`1.966 (2.491)`** | `94.6%` |
| **3 min** | `4.982 (5.788)` | `3.830 (4.475)` | `5.054 (5.664)` | **`3.140 (4.071)`** | `77.7%` |
| **5 min** | `8.062 (9.165)` | `5.723 (6.492)` | `6.818 (7.657)` | **`5.214 (6.407)`** | `49.1%` |

## 3. Outcome & Recommendation
**Outcome C (Predictive engine remains inferior):** Recommend retaining **`10-Step Linear Trend` / `Persistence`** as the primary short-horizon baseline and preserving `heuristic_uncertainty_band` as an uncalibrated heuristic indicator only.
