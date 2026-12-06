# Stage 14.5.5 — Manuscript Figure Audit

**Date:** 2026-12-06  
**Inspected Figures (`docs/figures/manuscript/`):**
1. `fig1_cpu_throughput_scaling.png` (`2250x1260`, `300.0 DPI`)
2. `fig2_cpu_latency_percentiles.png` (`2250x1260`, `300.0 DPI`)
3. `fig3_atzri_ablation_mechanistic.png` (`2400x1290`, `300.0 DPI`)
4. `fig4_ema_stability_responsiveness.png` (`2550x1140`, `300.0 DPI`)

---

## 1. Verification Results

| Figure | Source Data Match | Labels, Units & Context | Visual Inspection Finding |
|---|---|---|---|
| `fig1_cpu_throughput_scaling.png` | Matches `stage11_4_cpu_benchmarks.json` (`n=5` mean ± SD) | Clear FPS units, `(n = 5 trials/config, 5.0 s window)` title | **Clean** — no overlapping text or clipped bars |
| `fig2_cpu_latency_percentiles.png` | Matches `stage11_4_cpu_benchmarks.json` (`p50/p95/p99`) | Clear `In-Slot Latency (ms)` y-axis, `(n = 5 trials)` title | **Clean** — well-spaced legend and bars |
| `fig3_atzri_ablation_mechanistic.png` | Matches `stage11_2_atzri_ablation.json` (`400` steps/cfg) | Explicitly titled `10 Synthetic Scenarios, 400 Steps/Config` | **Minor Visual Overlap** — upper-left legend slightly touches top of `Config C` `0.9922` Specificity bar |
| `fig4_ema_stability_responsiveness.png` | Matches `stage12_5_ema_simulation.json` (`alpha 0.20..1.00`) | Clear dual-panel axes (`Output/Input SD Ratio`, `Delay (Steps)`) | **Clean** — crisp markers and non-overlapping legend |

## 2. Recommendation

All 4 figures use exact raw JSON data and 300-DPI resolution. Recommend increasing `ylim` to `(0, 1.25)` or moving the legend outside the plot area on `fig3_atzri_ablation_mechanistic.png` before final journal submission.

**Verdict:** **`PASS WITH MINOR CORRECTIONS`**
