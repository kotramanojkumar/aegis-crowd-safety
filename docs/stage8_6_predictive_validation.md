# Stage 8.6 — Predictive AI Validation Report (`152` Held-Out Steps)

**Command:** `.\.venv\Scripts\python.exe experiments/stage8/run_stage8_6_7_stats_pred.py`  
**Artifacts:** `experiments/stage8/stage8_6_7_results.json`, `docs/figures/stage8_predictive_horizons.png`.

---

## 1. Horizon-Specific Chronological Evaluation (`200`-step series, `40`-step warmup, `152` held-out steps)

| Horizon | Model | MAE | RMSE | Bias | Empirical Coverage (Mean Width) |
| :---: | :--- | :---: | :---: | :---: | :---: |
| **1 min** (`2` steps) | `PredictiveCongestionEngine` | 2.099 | 2.635 | -0.336 | 93.4% (`10.85`) |
| **1 min** (`2` steps) | Persistence Baseline | 1.901 | 2.443 | -0.270 | — |
| **1 min** (`2` steps) | 5-Step Moving Average | 2.871 | 3.292 | -0.487 | — |
| **1 min** (`2` steps) | **10-Step Linear Trend** | **1.724** | **2.224** | -0.152 | — |
| **3 min** (`5` steps) | `PredictiveCongestionEngine` | 4.454 | 5.207 | -0.822 | 73.0% (`11.66`) |
| **3 min** (`5` steps) | Persistence Baseline | 3.612 | 4.154 | -0.638 | — |
| **3 min** (`5` steps) | **10-Step Linear Trend** | **2.835** | **3.508** | -0.285 | — |
| **5 min** (`8` steps) | `PredictiveCongestionEngine` | 6.987 | 8.059 | -1.053 | 55.9% (`12.15`) |
| **5 min** (`8` steps) | Persistence Baseline | 5.329 | 5.993 | -1.026 | — |
| **5 min** (`8` steps) | **10-Step Linear Trend** | **4.427** | **5.511** | -0.429 | — |

## 2. Negative Result & Uncertainty Conclusion
- On this `152`-step sinusoidal + surge series, `PredictiveCongestionEngine` **underperformed** both `10-Step Linear Trend` and `Persistence` across all three horizons (`1`, `3`, `5` min) due to aggressive 1-step slope + `flow_pressure` extrapolation.
- `heuristic_uncertainty_band` coverage drops from `93.4%` (`1-min`) to `73.0%` (`3-min`) and `55.9%` (`5-min`), confirming it is an uncalibrated heuristic spread rather than a 95% CI.
