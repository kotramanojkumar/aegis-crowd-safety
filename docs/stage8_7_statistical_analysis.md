# Stage 8.7 — Statistical Reliability Analysis (`n=5` Repeated Trials)

**Command:** `.\.venv\Scripts\python.exe experiments/stage8/run_stage8_6_7_stats_pred.py`  
**Artifacts:** `experiments/stage8/stage8_7_trials.csv`, `docs/figures/stage8_stat_trials_fps.png`.

| Streams (`N`) | Trials (`n`) | Agg FPS Mean ± SD | Agg FPS Median (IQR) | p95 Latency Mean ± SD (ms) | Total Drops |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **1** | 5 | `4.46 ± 0.65` | `4.10` (`0.90`) | `473.20 ± 310.70` | `0` |
| **2** | 5 | `6.72 ± 0.11` | `6.80` (`0.20`) | `1271.97 ± 25.12` | `0` |
| **4** | 5 | `10.60 ± 0.45` | `10.60` (`0.80`) | `2735.77 ± 87.34` | `0` |

**Interpretation:** Back-to-back multi-trial CPU runs exhibit laptop thermal throttling compared to rested 2-trial runs (`10.7–20.7 FPS`), while `total_drops_all_trials` remained `0` across all 15 runs. Sample size (`n=5`) is reported descriptively (mean/SD/median/IQR) without parametric p-value claims.
