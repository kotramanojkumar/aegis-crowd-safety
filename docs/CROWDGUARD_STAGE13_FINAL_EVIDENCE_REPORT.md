# CrowdGuard AI — Stage 13 Final Evidence & Research Baseline Report

**Project:** CrowdGuard AI (`AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System`)  
**Date:** 2026-12-06  
**Status:** **Frozen Research Baseline (Ready for Manuscript Planning)**

---

## 1. Corrections Made & Files Modified

- **Production Correction (`1` file):** [vision/atzri.py](file:///C:/Users/manoj/Desktop/HACKATHON/vision/atzri.py#L196-L197) — Added `max(0.0, ...)` lower-bound clamping to `O` and `D` in `ATZRIEngine.assess_zone()` so negative/corrupt sensor inputs cannot produce negative ATZRI scores (`-3.9` defect fixed; all valid `>= 0` outputs unchanged).
- **New Regression Tests (`1` file):** [tests/backend/test_stage13_atzri_validation.py](file:///C:/Users/manoj/Desktop/HACKATHON/tests/backend/test_stage13_atzri_validation.py) (`3` tests).
- **Zero Unintended Changes:** All ATZRI weights (`wD..wP`, `env_weight`), thresholds (`22/25, 47/50, 72/75`), `ema_alpha=0.35`, `window_size=15`, DB schemas, and `PredictiveCongestionEngine` remain untouched.

---

## 2. Final Regression Test Results

- **Backend & System Pytest:** **`116 passed, 0 failed`** (`22` warnings, `109.29 s`).
- **Frontend Build (`tsc -b && vite build`):** **Passed** (`4.27 s`).
- **Frontend Vitest:** **`5 passed, 0 failed`** (`414 ms`).

---

## 3. Frozen Technical & Experimental Baseline

1. **ATZRI Final Mathematical Status ([stage13_1_atzri_input_correction.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage13_1_atzri_input_correction.md), [stage13_2_risk_ceiling_assessment.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage13_2_risk_ceiling_assessment.md)):**
   - All `7+1` indicators are bounded to `[0, 1]`.
   - `normal` zones have an intentional structural $R_{\text{cam}}$ ceiling of `75.0` (`wZ=0.18`, `wE=0.07` inactive unless `restricted`/`danger` or `entry_exit`/`emergency`), requiring `Env > 0` to exceed `75.0` cleanly.
2. **EMA Operational Implications ([stage13_3_ema_responsiveness_final.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage13_3_ema_responsiveness_final.md)):**
   - Production `alpha = 0.35` + hysteresis reduces boundary noise SD by `~55%` (`0.450x`) and boundary flips from `25 -> 1`, while adding `+1` step to `HIGH`, `+5` steps to `CRITICAL` (`20 -> 80` jump), and a `7.33`-step mean delay (EMA + `P` persistence) in Stage 11.2's ablation.
3. **ATZRI Evidence Positioning ([stage13_4_atzri_evidence_finalization.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage13_4_atzri_evidence_finalization.md)):**
   - Stage 11.2 (`6/6` hazard scenarios detected, `31 -> 0` stale-weather FP reduction) is frozen strictly as **controlled mechanistic ablation**.
   - Stage 11.3 (`9/9` benign windows, `1.0000` specificity) establishes benign false-alarm control; **real-world crowd-hazard recall remains `NOT VALIDATED`**.
4. **CPU Benchmark Baseline ([stage13_5_cpu_benchmark_evidence_freeze.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage13_5_cpu_benchmark_evidence_freeze.md)):**
   - `pytorch_n1`: `15.97 ± 1.76 FPS`; `pytorch_n2`: `21.40 ± 2.35 FPS`; `pytorch_n4`: `30.40 ± 3.27 FPS`; `pytorch_n6`: `30.72 ± 2.38 FPS` (`5.12 FPS/cam`, `100%` CPU); `onnx_n1`: `5.16 ± 0.25 FPS` (`3.09x` PyTorch default speedup, Welch $t=13.605$).
   - `0` timeouts, `0` queue drops, `0` starved cameras, `100%` clean teardown across `25` trials (`max_concurrent=4`).
5. **Predictive AI & Privacy ([stage13_6_predictive_claim_review.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage13_6_predictive_claim_review.md), [stage13_7_privacy_final_confirmation.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage13_7_privacy_final_confirmation.md)):**
   - `PredictiveCongestionEngine` is **`UNSUPPORTED`** as a research contribution (excluded from defended claims; historical results preserved).
   - Zero-persistence RAM-only processing, zero facial recognition/biometrics, camera-scoped ByteTrack IDs, and aggregate-only DB persistence are confirmed intact.

---

## 4. Remaining Experimental Gaps & Publication Recommendation

- **Claim Matrix:** [stage13_8_final_claim_evidence_matrix.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage13_8_final_claim_evidence_matrix.md) (`2` `EXPERIMENTALLY SUPPORTED`, `3` `MECHANISTICALLY SUPPORTED`, `1` `PARTIALLY SUPPORTED`, `3` `VERIFIED IMPLEMENTATION`, `2` `NOT VALIDATED`, `1` `UNSUPPORTED`).
- **Remaining Gaps:** (1) MOT17 / standard pedestrian tracking accuracy (`MOTA/IDF1/HOTA`) remains `NOT EVALUATED`; (2) real-world hazardous crowd video sensitivity with $\ge 2$ annotators ($\kappa$) remains `NOT EVALUATED`.
- **Publication Recommendation:** Ready for **manuscript planning** as an **applied systems, privacy-by-design, and CPU-scheduling paper** (with mechanistic ATZRI ablation), provided unsupported predictive-AI claims are omitted and Gaps (1)–(2) are explicitly stated as limitations/future work (or resolved before submitting to an empirical CV/ML venue).
