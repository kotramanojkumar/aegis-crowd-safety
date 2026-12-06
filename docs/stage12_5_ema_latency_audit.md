# Stage 12.5 — EMA Latency and Alert Stability Audit

**Date:** 2026-12-06  
**Simulation Script:** [audit_12_5_ema_simulation.py](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage12/audit_12_5_ema_simulation.py)  
**Raw Outputs:** [stage12_5_ema_simulation.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage12/stage12_5_ema_simulation.json)

---

## 1. Origin of Stage 11's `7.33`-Step Delay

- The `7.33`-step delay in Stage 11.2 was **empirically measured** across the `6` synthetic hazard scenarios in Config **G**, **not** analytically estimated.
- Crucially, that `7.33`-step delay reflects **two compounded temporal mechanisms** in `ATZRIEngine`:
  1. **EMA smoothing** (`alpha = 0.35`, attenuated further by `reliability` via `eff_alpha = 0.35 * max(0.15, reliability)`).
  2. **Temporal persistence `P`** (`wP = 0.10`, `deque(maxlen=15)` requiring `elevated_count / 7` steps $\ge 40.0$ to reach `P = 1.0`).
- **Sampling-Frequency Dependence:** Because `ATZRIEngine.assess_zone()` updates once per processed frame/cycle rather than per wall-clock second, a `7`-step lag equals `0.47 s` at `15 FPS`, `1.37 s` at `5.12 FPS` (`N=6` CPU saturation), and `7.0 s` at `1 Hz` polling.

---

## 2. Isolated EMA & Hysteresis Simulation Results

| `alpha` | Step (`20->80`) to `HIGH` | Step (`20->80`) to `CRIT` | Ramp (`+3/step`) Lag `HIGH` / `CRIT` | Recovery (`80->20`) Clear `HIGH` / to `LOW` | Noise SD Ratio | Noise Flips (Hyst / No-Hyst) | False `HIGH` Steps (`N=60`) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| `0.20` | `3` | `11` | `4 / 5` | `3 / 15` | `0.303` | `0 / 0` | `0` |
| **`0.35` (Prod)** | **`1`** | **`5`** | **`2 / 2`** | **`1 / 8`** | **`0.450`** | **`1 / 5`** | **`7`** |
| `0.50` | `0` | `3` | `1 / 1` | `1 / 4` | `0.583` | `7 / 7` | `13` |
| `0.70` | `0` | `2` | `1 / 0` | `0 / 2` | `0.748` | `13 / 17` | `24` |
| `1.00` (Raw) | `0` | `0` | `0 / 0` | `0 / 0` | `1.002` | `19 / 25` | `28` |

---

## 3. Analytical Conclusions (No Production Changes Made)

1. **Quantified Stability–Responsiveness Trade-Off:** Production `alpha = 0.35` + `3`-point hysteresis cuts boundary noise SD by `55%` (`0.450x`) and reduces level flips from `25` (raw `alpha=1.00`, no hysteresis) down to **`1`**, at the cost of `1` step to `HIGH` and `5` steps to `CRITICAL` on a `20 -> 80` jump (`0.0` overshoot).
2. **Stale Environment & Recovery:** Stale weather (`0.5x` attenuation) reduces `env_contribution` symmetrically without altering `eff_alpha`; alert clearing (`80 -> 20`) takes `1` step to exit `HIGH` (`<47`) and `8` steps to reach `LOW` (`<22`).
3. **Architectural Observation for Emergency Thresholds:** While `alpha = 0.35` is well-suited for `MODERATE`/`HIGH` noise suppression, life-safety `CRITICAL` transitions (e.g., sudden stampede/intrusion) incur a `5`-step EMA lag (`+` `P` ramp-up). An asymmetric fast-attack / slow-decay or raw-score `CRITICAL` override could be explored in future work (not implemented here).
