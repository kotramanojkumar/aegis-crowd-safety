# Stage 12.3 — Statistical Integrity Audit

**Date:** 2026-12-06  
**Recomputation Script:** [audit_12_3_recompute_stats.py](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage12/audit_12_3_recompute_stats.py)  
**Raw Outputs:** [stage12_3_recomputed_stats.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage12/stage12_3_recomputed_stats.json)

---

## 1. Stage 11.2 Recomputation & Experimental-Unit Audit

Recomputing directly from `stage11_2_atzri_ablation.json` (`per_scenario`) confirms **exact arithmetic agreement** with Stage 11.2:
- **Config G:** `TP=98, FP=1, TN=257, FN=44`, `Sensitivity=0.6901`, `Specificity=0.9961`, `Precision=0.9899`, `F1=0.8133`, `False HIGH Rate=0.0039`, `Mean Delay=7.33` steps.
- **Experimental Unit Check:** Because the `400` steps belong to `10` autocorrelated scenarios (EMA + `W=15` persistence), treating `n=400` as i.i.d. for confidence intervals or $p$-values would be invalid. At the proper **scenario-level unit ($N=10$: $6$ positive, $4$ negative)**:
  - **Config A/B:** Scenario recall `5/6 (0.8333)`, scenario specificity `2/4 (0.5000)` (`2` FP scenarios: `S6, S7`).
  - **Config C:** Scenario recall `5/6 (0.8333)`, scenario specificity `3/4 (0.7500)`.
  - **Config D:** Scenario recall `4/6 (0.6667)`, scenario specificity `4/4 (1.0000)`.
  - **Config E:** Scenario recall `5/6 (0.8333)`, scenario specificity `4/4 (1.0000)`.
  - **Config F:** Scenario recall `6/6 (1.0000)`, scenario specificity `3/4 (0.7500)`.
  - **Config G:** Scenario recall `6/6 (1.0000)`, scenario specificity `4/4 (1.0000)`.

---

## 2. Stage 11.4 Recomputation & CI Audit (`n = 5` Independent Trials/Config)

Recomputing directly from `stage11_4_cpu_benchmarks_trials.csv` confirms **exact agreement** with Stage 11.4 & 11.5:

| Config | `n` | Agg FPS Mean ± SD | Median | 95% $t$-CI ($df=4$) | Per-Cam FPS | `p50` / `p95` / `p99` (ms) | Peak RSS (MB) | Timeouts / Drops / Starved |
|---|---:|---:|---:|---|---:|---:|---:|---|
| `pytorch_n1` | `5` | `15.967 ± 1.758` | `15.529` | `[13.784, 18.150]` | `15.967` | `61.11 / 78.51 / 102.36` | `539.48` | `0 / 0 / 0` |
| `pytorch_n2` | `5` | `21.404 ± 2.354` | `20.693` | `[18.481, 24.327]` | `10.702` | `92.73 / 107.09 / 119.53` | `735.18` | `0 / 0 / 0` |
| `pytorch_n4` | `5` | `30.400 ± 3.267` | `31.011` | `[26.344, 34.457]` | `7.600` | `129.96 / 153.15 / 186.92` | `941.64` | `0 / 0 / 0` |
| `pytorch_n6` | `5` | `30.718 ± 2.384` | `30.994` | `[27.757, 33.678]` | `5.120` | `127.92 / 155.70 / 172.93` | `1108.86` | `0 / 0 / 0` |
| `onnx_n1` | `5` | `5.164 ± 0.249` | `5.209` | `[4.855, 5.474]` | `5.164` | `184.45 / 224.73 / 240.33` | `1051.54` | `0 / 0 / 0` |

### Statistical Method & Hypothesis Tests
- **CI Suitability:** Student's $t$-interval ($df = 4, t_{0.975,4} = 2.7764$) is appropriate for $n=5$ independent trials (each trial initializes fresh threads, runs a `1.0 s` warmup, measures a `5.0 s` window, and joins all workers before the next trial).
- **PyTorch vs. ONNX (`N=1`):** Welch's two-sample $t$-test yields $t = 13.605$, $df_{\text{Welch}} = 4.16$ ($p < 0.001$), confirming a statistically significant **`3.09x`** throughput advantage for PyTorch on this CPU.
- **Saturation (`N=4` vs. `N=6`):** Overlapping 95% CIs (`[26.344, 34.457]` vs. `[27.757, 33.678]`) confirm no statistically significant aggregate throughput gain beyond `4` concurrent streams.
