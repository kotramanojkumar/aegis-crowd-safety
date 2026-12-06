# Stage 13.3 — EMA and Alert Responsiveness Finalization

**Date:** 2026-12-06  
**Production Parameters (Unchanged):** `ema_alpha = 0.35`, `window_size = 15`, hysteresis `22/25, 47/50, 72/75` ([atzri.py](file:///C:/Users/manoj/Desktop/HACKATHON/vision/atzri.py))  
**Simulation Artifact:** [stage12_5_ema_simulation.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage12/stage12_5_ema_simulation.json)

---

## 1. Decomposing Delay Sources

Total alert delay in `ATZRIEngine` arises from **three distinct mechanisms**:
1. **EMA Lag (`eff_alpha = 0.35 * max(0.15, reliability)`):** Attenuates sudden step jumps and scales inversely with camera `reliability`.
2. **Temporal Persistence (`P`, `wP = 0.10`, `deque(maxlen=15)`):** Requires `7` steps with `smooth >= 40.0` before `P` contributes its full `10.0` camera points.
3. **Hysteresis (`3`-point band):** Adds `0–1` step on alert clearing (`<47` to exit `HIGH`, `<22` to exit `LOW`).

---

## 2. Finalized Measured Trade-Offs (Production `alpha = 0.35`)

- **Isolated EMA Simulation (`20 -> 80` step & `48.0 ± 3.5` boundary noise):**
  - **~55% Noise SD Reduction:** Output/input noise SD ratio = `0.450` (vs. `1.002` at `alpha = 1.00`).
  - **Boundary Flips Reduced `25 -> 1`:** `1` flip with `alpha = 0.35` + hysteresis vs. `25` flips at `alpha = 1.00` without hysteresis (`5` flips at `alpha = 0.35` without hysteresis).
  - **Step Response Delay:** `+1` step to `HIGH` (`>=50`), `+5` steps to `CRITICAL` (`>=75`), `0.0` overshoot.
  - **Gradual Ramp (`+3/step`):** `+2` steps lag to `HIGH` and `+2` steps to `CRITICAL`.
  - **Recovery (`80 -> 20`):** `1` step to clear `HIGH` (`<47`), `8` steps to reach `LOW` (`<22`).
- **Why Stage 11.2 Measured `7.33` Steps:** The `7.33`-step mean delay across Stage 11.2's `6` synthetic hazard scenarios is scenario-dependent (reflecting marginal hazard raw scores just above `50.0` that required both EMA convergence and `P`-persistence ramp-up), **not** a fixed constant.
- **Sampling-Rate Dependence:** At `15 FPS`, `5–7` steps = `0.33–0.47 s`; at `5.12 FPS` (`N=6`), `0.98–1.37 s`. No smoothing parameter was changed, and `alpha = 0.35` is presented as a **quantified trade-off**, not claimed as globally optimal.
