# Stage 13.4 — ATZRI Experimental Evidence Finalization

**Date:** 2026-12-06  
**Source Artifacts:** [stage11_2_atzri_ablation.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_2_atzri_ablation.json), [stage11_3_video_eval.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_3_video_eval.json)

---

## 1. Accurate Positioning of Stage 11.2 (Mechanistic Ablation Only)

As established in Stage 12.2, Stage 11.2's `10` scenarios (`400` steps/config) use regime toggles (`haz`) that simultaneously generate ATZRI's normalized inputs and `gt_hazard` labels. Therefore, Stage 11.2 is **controlled mechanistic ablation**, **NOT** independent real-world emergency ground truth. Step-level precision (`0.9899`) and specificity (`0.9961`) must **not** be presented as real-world emergency detection accuracy.

---

## 2. Separated Evidence Categories

1. **Mechanistic Evidence (Stage 11.2, `10` synthetic scenarios):**
   - Complete ATZRI (**Config G**) detected **`6/6`** configured hazard scenarios (vs. **`5/6`** for occupancy-only **A/B** and **`4/6`** for **D**).
   - `0.5x` staleness attenuation (**Config G** vs. **F**) reduced `S9` stale-weather false positives from **`31` to `0`**.
   - Measured EMA + persistence delay trade-off was **`7.33` steps**.
2. **Human-Labelled Benign-Video Evidence (Stage 11.3, `9` `1.0 s` windows, `2` unique local clips):**
   - Specificity = **`1.0000`** (`9/9` benign `LOW` windows, `0` false `MODERATE+`/`HIGH`/`CRITICAL` alerts); single annotator (`Cohen's kappa = NOT APPLICABLE`).
3. **Independent Real-World Hazard Evidence:**
   - **None currently available (`NOT EVALUATED`)** — `0` real-world hazardous crowd video windows in local clips. **Real-world crowd-hazard sensitivity/recall remains unvalidated.**
4. **Untested Claims:** Real-world multi-venue alert latency under live crowd crush/panic events.
