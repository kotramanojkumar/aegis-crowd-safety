# Stage 11.2 — ATZRI 7-Configuration Ablation Results

**Date:** 2026-12-06  
**Raw Data:** [stage11_2_atzri_ablation.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_2_atzri_ablation.json) | [stage11_2_atzri_ablation_summary.csv](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_2_atzri_ablation_summary.csv)

---

## 1. Quantitative Ablation Summary (`400` steps per configuration)

| Config | Sensitivity | Specificity | Precision | F1 | False HIGH Rate | Hazard Scenarios Detected | Mean Delay (steps) | Level Flips | Mean \|ΔScore\| |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **A** (Occ only) | `0.8592` | `0.9147` | `0.8472` | `0.8531` | `0.0853` | `5/6` | `0.00` | `53` | `2.23` |
| **B** (Occ+Dens) | `0.8592` | `0.9147` | `0.8472` | `0.8531` | `0.0853` | `5/6` | `0.00` | `63` | `2.05` |
| **C** (+Motion+Flow) | `0.8592` | `0.9922` | `0.9839` | `0.9173` | `0.0078` | `5/6` | `0.00` | `14` | `2.25` |
| **D** (+Zone) | `0.6479` | `1.0000` | `1.0000` | `0.7863` | `0.0000` | `4/6` | `1.50` | `14` | `1.76` |
| **E** (+Temp/EMA/Hyst) | `0.5704` | `0.9961` | `0.9878` | `0.7232` | `0.0039` | `5/6` | `7.40` | `17` | `1.24` |
| **F** (+Env, No Stale Atten) | `0.6901` | `0.8760` | `0.7538` | `0.7206` | `0.1240` | **`6/6`** | `7.33` | `19` | `1.36` |
| **G** (Complete ATZRI) | `0.6901` | **`0.9961`** | **`0.9899`** | `0.8133` | **`0.0039`** | **`6/6`** | `7.33` | `18` | `1.34` |

---

## 2. Score Distribution Separation (Benign vs. Hazard Steps)

| Config | Benign Mean | Benign Max | Hazard Mean | Hazard Min |
|---|---:|---:|---:|---:|
| **A** | `32.52` | `80.0` | `63.20` | `30.0` |
| **B** | `30.91` | `77.0` | `65.74` | `30.8` |
| **C** | `27.02` | `60.7` | `66.82` | `46.6` |
| **D** | `19.65` | `43.8` | `52.82` | `38.2` |
| **E** | `19.95` | `53.1` | `49.76` | `17.7` |
| **F** | `23.89` | `53.1` | `53.14` | `17.7` |
| **G** | `21.43` | `53.1` | `53.14` | `17.7` |

---

## 3. Component-by-Component Scientific Findings

1. **Why Occupancy-Only (A/B) Fails in Practice:**
   - Completely missed `S4_restricted_intrusion` (`5/6` hazard scenarios detected).
   - Generated `22` false HIGH steps (`false_high_rate = 0.0853`): `2` on `S6_transient_noise_spike` and `20` on `S7_boundary_oscillation` (`39` level flips in `S7` alone; `53–63` total flips).
2. **Motion + Flow (C) Sharply Cuts False Positives:**
   - Reduced false HIGH rate from `0.0853` to `0.0078` and level flips from `63` to `14` (`F1 = 0.9173`), but still missed `S4_restricted_intrusion`.
3. **Zone Sensitivity (D) & Weight Dilution Trade-Off:**
   - Adding `wZ + wE` (`0.25` combined weight) enabled detection of `S4_restricted_intrusion`, **but** lowered scores in `normal` zones (`Z=0, E=0`), causing `S5_panic_motion_surge` and `S8_severe_weather_fresh` to drop below `50.0` (`4/6` scenarios detected).
4. **Temporal Persistence + EMA + Hysteresis (E):**
   - Persistence (`P`) recovered `S5_panic_motion_surge` (`5/6` scenarios detected) and eliminated `S6`/`S7` false alerts (`FP = 1`, occurring only as a 1-step hysteresis decay tail in `S10`).
   - Mean step-to-step score delta dropped to `1.24`, **at the cost of a `7.40`-step mean detection delay** (`sensitivity = 0.5704`).
5. **Environmental Risk & Staleness Attenuation (F vs. G):**
   - Adding environmental risk enabled `S8_severe_weather_fresh` detection (`6/6` hazard scenarios).
   - Without staleness attenuation (**F**), `S9_stale_weather_benign` produced `31` false HIGH steps (`false_high_rate = 0.1240`, `precision = 0.7538`).
   - With `0.5x` staleness attenuation (**G**, production ATZRI), `S9` false positives dropped from **`31` to `0`**, achieving **`6/6` scenario recall**, **`0.9899` precision**, **`0.9961` specificity**, and **`0.0039` false HIGH rate**, while preserving `7.33`-step EMA smoothing lag as an explicit, measured limitation.

> **Scope Caveat:** These scenarios are deterministic synthetic stress tests designed to isolate ATZRI signal mechanics; they do not establish real-world empirical generalization (see Stage 11.3 for human-labelled video validation).
