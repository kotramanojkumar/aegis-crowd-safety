# Stage 14.5.1 — Experimental Evidence Audit

**Date:** 2026-12-06  
**Scope:** Trace every quantitative result in `research/manuscript_package/` and `docs/stage14_7_final_results_tables_figures.md` to raw JSON/CSV artifacts and scripts.

---

## A. COCO128 Object Detection & Counting
- **Raw Sources:** [stage8_2_4_8_coco128_results.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage8/stage8_2_4_8_coco128_results.json), [run_stage9_1_coco126_audit.py](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage9/run_stage9_1_coco126_audit.py), [stage9_1_coco126_audit.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage9/stage9_1_coco126_audit.json).
- **Verified Numbers:** `126` strictly paired images (`2` unmatched images `000000000250`, `000000000508` and `2` unmatched labels `000000000656`, `000000000659` excluded in Stage 9), `254` GT person boxes, `conf=0.25`, `IoU=0.50`: `TP=166, FP=41, FN=88`, `Precision=0.8019`, `Recall=0.6535`, `F1=0.7202`, `AP50=0.6360`, `mAP50-95=0.4772` (Stage 8), `Counting MAE=0.5952`, `Inf-only FPS=13.15` (`76.06 ms`, Stage 9).
- **Audit Note:** Correctly described as a small generic dataset, **not** a dense-crowd benchmark. Minor provenance note: detection metrics (`AP50`, `Precision`, `Recall`, `F1`) originate from Stage 8's `detection_iou50` JSON while `Counting MAE` and `13.15 FPS` originate from Stage 9's warmed-up `126`-image script; both evaluate the same `254` GT person boxes at `conf=0.25`.

## B. CPU Benchmark (`stage11_4_cpu_benchmarks.json`, `trials.csv`)
- **Verified:** Intel Core i7-1360P CPU-only, `1.0 s` warmup, `5.0 s` measurement, `5` independent trials/config:
  - `pytorch_n1`: `15.967 ± 1.758 FPS` (`15.97 ± 1.76`), `p95=78.51 ms`, `0` timeouts/drops/starved.
  - `pytorch_n2`: `21.404 ± 2.354 FPS` (`21.40 ± 2.35`), `10.702 FPS/cam`.
  - `pytorch_n4`: `30.400 ± 3.267 FPS` (`30.40 ± 3.27`), `7.600 FPS/cam`.
  - `pytorch_n6`: `30.718 ± 2.384 FPS` (`30.72 ± 2.38`), `5.120 FPS/cam`, `100.00%` CPU.
  - `onnx_n1`: `5.164 ± 0.249 FPS` (`5.16 ± 0.25`), `3.09x` PyTorch default speedup (Welch $t=13.605, df=4.16, p<0.001$).
- **Verified Invariants:** `0` timeouts, `0` queue drops, `0` starved cameras, `100%` (`25/25`) clean worker teardown. Properly scoped to shipped default runtime configurations on this CPU.

## C. ATZRI Ablation (`stage11_2_atzri_ablation.json`)
- **Verified:** `7` configs (`A–G`), `10` synthetic scenarios, `400` steps/config. Complete ATZRI (`G`) detected `6/6` hazard scenarios (vs. `5/6` `A/B`, `4/6` `D`), reduced `S9` stale-weather FP from `31` (`F`) to `0`, at `7.33`-step mean lag.
- **Independence Check:** Scenario labels are **algorithm-coupled** (`haz` regime toggle); correctly classified as **mechanistic ablation**, not independent real-world hazard accuracy.

## D. Benign-Video Validation (`stage11_3_video_eval.json`)
- **Verified:** `9` `1.0 s` windows across `2` unique local clips (`demo_crowd.mp4`, `crossing_test.mp4`; `demo.mp4` excluded as SHA-256 duplicate), `9/9` `LOW` (`specificity=1.0000`), `0` positive hazard windows. Sensitivity/recall/F1 explicitly `NOT EVALUATED`.

## E. EMA Simulation (`stage12_5_ema_simulation.json`)
- **Verified:** `alpha=0.35` + hysteresis: `noise_sd_ratio = 0.450` (`~55%` SD reduction), boundary flips `25 -> 1`, `+1` step to `HIGH`, `+5` steps to `CRITICAL` (`20->80` step). Explicitly framed as simulation trade-off, not real-world validation.

**Verdict:** **`PASS`** (with minor provenance note on Stage 8 vs. Stage 9 COCO128 split).
