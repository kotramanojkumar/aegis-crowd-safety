# Springer Multimedia Tools and Applications (MTAP) Formatting & Integrity Guidelines

- **Target Journal:** Springer *Multimedia Tools and Applications* (note: clean `article` class structured for transfer to Springer Nature `sn-jnl` template).
- **Citation Style:** Numeric bracket citations (`\citep` / `\cite` -> `[1]`, `[2, 3]`) matching Springer Math and Physical Sciences style.
- **Figures:** Reuse ONLY the 4 verified figures in `figures/`:
  - `figures/fig1_cpu_throughput_scaling.png`
  - `figures/fig2_cpu_latency_percentiles.png`
  - `figures/fig3_atzri_ablation_mechanistic.png`
  - `figures/fig4_ema_stability_responsiveness.png`
- **Mandatory Integrity Rules:**
  - Never invent MOT17 metrics (MOTA, IDF1, HOTA) — explicitly state MOT17 was NOT EVALUATED.
  - Never claim real-world crowd-hazard sensitivity/recall (only 9 benign windows were evaluated).
  - Never claim PredictiveCongestionEngine superiority (it underperformed baselines and is excluded).
  - Clearly label Stage 11.2 ATZRI ablation as controlled mechanistic ablation with algorithm-coupled labels.
  - Scope CPU benchmarks strictly to the tested Intel Core i7-1360P CPU and default runtime settings.
  - Keep all author, affiliation, funding, and ethics fields as explicit placeholders.
