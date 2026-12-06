# Stage 6.5 — ATZRI & Crowd Risk Validation Report

**Scope:** Mathematical formula verification against `vision/atzri.py`, 10-scenario input matrix, hysteresis/recovery behavior, and predictive uncertainty terminology verification.  
**Environment:** Python 3.14.0, `stage6_sec_db_atzri_api.py`, `test_stage5_4_predictive_atzri.py`, `test_phase4_ai.py`.

---

## 1. Verified Mathematical Formulation (`vision/atzri.py`)
- **Camera Risk (`R_cam`):** `100 * (wD*D + wO*O + wM*M + wF*F + wZ*Z + wE*E + wP*P)` with normalized default weights `wD=0.20, wO=0.18, wM=0.15, wF=0.12, wZ=0.18, wE=0.07, wP=0.10`.
- **Environmental Contribution:** Non-double-counted `Env in [0, 1]` (`0.7 * max(active) + 0.3 * mean(active)` across fused Heat Index/Apparent Temp, US AQI, and WMO weather code); `env_contribution = round(env_weight * 100 * Env * freshness_factor, 1)` (`1.0` if fresh, `0.5` if stale, `0.0` if missing).
- **Aggregation & Smoothing:** `raw_score = min(100.0, camera_score + env_contribution)`; EMA smoothing `eff_alpha = 0.35 * clamp(reliability, 0.15, 1.0)`; 3-point hysteresis at thresholds `25 / 50 / 75` (`22 / 47 / 72` lower bounds).

---

## 2. Reproducible Scenario Matrix (`stage6_sec_db_atzri_api.py`)

| Scenario | Score | Level | Cam Score | Env Contrib | Env Status | Key Reasons |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `zero_occ` | 0.0 | LOW | 0.0 | 0.0 | missing | Environmental telemetry missing (not treated as zero risk) |
| `low_occ` | 2.6 | LOW | 7.4 | 0.0 | missing | Environmental telemetry missing |
| `high_occ` (18/20) | 16.6 | LOW | 42.5 | 0.0 | missing | Occupancy high, Density elevated (EMA damped on step 1) |
| `cap_exceeded` (28/20) | 30.3 | MODERATE | 55.7 | 0.0 | missing | Occupancy, Density, Motion, Flow |
| `restricted_intrusion` (1/10) | 24.8 | LOW | 24.8 | 0.0 | missing | Restricted-zone intrusion detected |
| `exit_bottleneck` | 59.2 | HIGH | 59.2 | 0.0 | missing | Occupancy, Density, Motion, Flow |
| `fresh_env_hazard` | 56.0 | HIGH | 41.7 | 14.3 | fresh | Elevated environmental stress (+14.3 pts, status: fresh) |
| `stale_env_hazard` | 48.8 | MODERATE | 41.7 | 7.1 | stale | Elevated environmental stress (+7.1 pts, status: stale) |
| `low_cam_reliability` | 41.7 | MODERATE | 41.7 | 0.0 | missing | Damped EMA alpha (`0.35 * 0.2`) |
| `hazard_resolved_z1` (8 steps) | 1.0 | LOW | — | — | missing | Decays smoothly (`trend: stable`) |

---

## 3. Predictive Risk Integrity (`vision/predictive_ai.py`)
- Requires `>= 5` samples (`insufficient_data` guard returns `None` for `predicted_occupancy` and `heuristic_uncertainty_band`).
- Uses `"heuristic_uncertainty_band"` with `"uncertainty_basis": "residual_rmse_heuristic"` and does **not** claim calibrated 95% confidence interval coverage.
- **Verdict:** **PASS** (within synthetic/heuristic validation scope; held-out real-world predictive calibration remains **NOT TESTED**).
