# Stage 15 Numerical Evidence Audit

**Date:** 2026-12-06  
**Scope:** Verifies every numerical metric in `research/manuscript_draft/stage15/main.tex` and `tables/*.tex` against frozen raw JSON/CSV artifacts.

| Metric in `main.tex` | Exact Value | Raw Source File | Match |
|---|---:|---|---|
| COCO128 paired images / GT boxes | `126` / `254` | `stage9_1_coco126_audit.json`, `stage8_2_4_8_coco128_results.json` | **Exact** |
| COCO128 Precision / Recall / F1 / AP50 / mAP50–95 | `0.8019 / 0.6535 / 0.7202 / 0.6360 / 0.4772` | `stage8_2_4_8_coco128_results.json` | **Exact** |
| COCO128 Counting MAE / Inf FPS | `0.5952` / `13.15` | `stage9_1_coco126_audit.json` | **Exact** |
| CPU `pytorch_n1..n6` & `onnx_n1` FPS (`n=5`) | `15.97±1.76`, `21.40±2.35`, `30.40±3.27`, `30.72±2.38`, `5.16±0.25` | `stage11_4_cpu_benchmarks.json` | **Exact** |
| `N=6` per-cam FPS / CPU% / Welch `t` | `5.12` / `100.00%` / `t=13.605, p<0.001` | `stage11_4_cpu_benchmarks.json`, `stage12_3_recomputed_stats.json` | **Exact** |
| ATZRI Config G scenarios / spec / prec / F1 / delay | `6/6` / `0.9961` / `0.9899` / `0.8133` / `7.33` steps | `stage11_2_atzri_ablation.json` | **Exact** |
| Stale-weather FP reduction (`F -> G`) | `31 -> 0` (`0.1240 -> 0.0039` false HIGH rate) | `stage11_2_atzri_ablation.json` | **Exact** |
| Benign video specificity / windows | `1.0000` (`9/9` LOW) | `stage11_3_video_eval.json` | **Exact** |
| EMA `alpha=0.35` noise SD / flips / step lag | `0.450` (`~55%` cut) / `25 -> 1` / `+1` HIGH, `+5` CRIT | `stage12_5_ema_simulation.json` | **Exact** |
| Regression tests (Stage 13.9) | `116/116` pytest, `5/5` Vitest | `docs/stage13_9_final_regression.md` | **Exact** |
