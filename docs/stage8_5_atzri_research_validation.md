# Stage 8.5 — ATZRI Research Validation Report

**Implementation:** `vision/atzri.py` (`R_cam = 100 * sum(w_i * s_i)`, `R_raw = min(100, R_cam + env_weight * 100 * Env * freshness)`, EMA `eff_alpha = 0.35 * clamp(rel, 0.15, 1.0)`, 3-point hysteresis `[22/25, 47/50, 72/75]`).

## 1. Controlled Ablation & Scenario Evidence (`experiments/stage7/stage7_6_7_results.json`)
- **Synthetic Sub-Capacity Counterflow (`occ=8/20=40%`, `motion=0.8`, `flow=0.9`):**
  - `A_Occupancy_Only` (`40.0 MODERATE`) and `B_Occ_Plus_Density` (`40.0 MODERATE`) **miss** the hazard.
  - `C_Occ_Plus_Motion_Flow` (`67.0 HIGH`), `E_Vision7_Stale_Env` (`52.7 HIGH`), and `F_Complete_ATZRI` (`59.9 HIGH`) **detect** the hazard.
- **Physical USB Webcam Observation (`index 0`, empty room):** `occ=0`, `atzri=0.1 LOW`, `0` false alerts over `6.0s`.
- **Evidence Boundary:** All hazard-escalation results are from **synthetic scenarios**; ATZRI is **not** independently validated to predict real-world stampedes or emergencies without labelled real-incident video archives.
