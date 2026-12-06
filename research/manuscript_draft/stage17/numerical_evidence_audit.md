# Stage 17 Numerical Evidence Audit

**Date:** 2026-12-06  
All quantitative values in `stage17/main.tex` and `stage17/tables/table1`–`table6.tex` trace identically to:
- `experiments/stage8/stage8_2_4_8_coco128_results.json` & `experiments/stage9/stage9_1_coco126_audit.json`
- `experiments/stage11/stage11_2_atzri_ablation.json`, `stage11_3_video_eval.json`, `stage11_4_cpu_benchmarks.json`
- `experiments/stage12/stage12_3_recomputed_stats.json`, `stage12_5_ema_simulation.json`
- `docs/stage13_9_final_regression.md` (`116/116` pytest, `5/5` Vitest)

Zero metrics were invented or altered.
