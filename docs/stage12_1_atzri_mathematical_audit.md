# Stage 12.1 — ATZRI Mathematical Audit

**Date:** 2026-12-06  
**Audited Source:** [atzri.py](file:///C:/Users/manoj/Desktop/HACKATHON/vision/atzri.py) (lines `1–309`, read-only)  
**Verification Script:** [audit_12_1_atzri_math.py](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage12/audit_12_1_atzri_math.py) | [stage12_1_math_audit.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage12/stage12_1_math_audit.json)

---

## 1. Exact Mathematical Formulation (`vision/atzri.py`)

### 1.1 Primary 7 Camera Factors (`[0, 1]` nominal)
- **Density (`D`):** `min(1.0, density_sqm / max(0.1, density_limit))` if `density_sqm is not None` else `O` (`wD = 0.20`)
- **Occupancy (`O`):** `min(1.0, occupancy / max(1, max_occupancy))` (`wO = 0.18`)
- **Movement Anomaly (`M`):** `max(0.0, min(1.0, motion_anomaly))` (`wM = 0.15`)
- **Flow Inconsistency (`F`):** `max(0.0, min(1.0, flow_inconsistency))` (`wF = 0.12`)
- **Zone Violation (`Z`):** `1.0` if `zone_type in ("restricted", "danger") and occupancy > 0` else `0.0` (`wZ = 0.18`)
- **Exit Congestion (`E`):** `min(1.0, O * (0.5 + 0.5 * F))` if `zone_type in ("entry_exit", "emergency")` else `0.0` (`wE = 0.07`)
- **Temporal Persistence (`P`):** `min(1.0, elevated_count / max(1, window_size // 2))` where `elevated_count = sum(1 for v in hist if v >= 40.0)` over `deque(maxlen=15)` (`wP = 0.10`)

`ATZRIWeights.normalized()` divides `wD..wP` by their sum (`1.00`) and clamps `env_weight` to `[0.0, 0.35]` (default `0.15`).
$$R_{\text{cam}} = 100 \cdot (w_D D + w_O O + w_M M + w_F F + w_Z Z + w_E E + w_P P)$$

### 1.2 Environmental Contribution (`+1` Non-Double-Counted Term)
- **Thermal Stress:** Fuses `heat_index_c` (Rothfusz Heat Index when $T \ge 26.7^\circ\text{C}$ and $RH \ge 40\%$) and `apparent_temperature_c` via `max(candidates)` mapped linearly from $[27^\circ\text{C}, 42^\circ\text{C}] \to [0, 1]$ (never double-counts `T` and `RH`).
- **Air Quality:** `us_aqi` mapped linearly from $[50, 250] \to [0, 1]$.
- **Severe Weather:** `1.0` if `severe_weather` or `weather_code >= 95`; `0.6` if `weather_code >= 63`; else `0.0`.
- **Compounding:** `env_norm = min(1.0, 0.7 * max(active) + 0.3 * mean(active))`.
- **Freshness Attenuation:** `freshness_factor = 0.5` if `env.stale` else `1.0`; `env_contribution = round(env_weight * 100.0 * env_norm * freshness_factor, 1)` (max `15.0` fresh, `7.5` stale).
- **Additive Clamped Fusion:** `raw_score = min(100.0, camera_score + env_contribution)`. Calm weather (`env_contribution = 0.0`) cannot dilute `camera_score`.

### 1.3 Temporal Smoothing & Hysteresis
- **EMA:** `eff_alpha = ema_alpha * max(0.15, min(1.0, reliability))` (default `ema_alpha = 0.35`); `smooth = round((1 - eff_alpha) * prev_score + eff_alpha * raw_score, 1)` (initialized to `raw_score` on step `0`).
- **Hysteresis (`_level_with_hysteresis`):**
  - `CRITICAL`: enter $\ge 75.0$, stay $\ge 72.0$
  - `HIGH`: enter $\ge 50.0$, stay $\ge 47.0$
  - `MODERATE`: enter $\ge 25.0$, stay $\ge 22.0$
  - `LOW`: $< 22.0$ (or $< 25.0$ if previously `LOW`)

---

## 2. Edge-Case Verification Results (Measured)

| Edge Case | Measured Output | Audit Finding |
|---|---|---|
| All factors zero | `score = 0.0, level = LOW` | **Pass** |
| All factors max (`restricted`, step 0) | `camera_score = 83.0` (`P=0, E=0`), `env = 15.0`, `score = 98.0 (CRITICAL)` | **Pass** |
| Normal zone max (`D=O=M=F=P=1.0`, calm env) | `camera_score = 75.0`, `score = 74.9 (HIGH)` after EMA rounding | **Structural Ceiling**: Because `wZ=0.18, wE=0.07` are `0` in `normal` zones, `R_cam <= 75.0` without `Env > 0` |
| One factor max (`M=1.0` only) | `score = 15.0 (LOW)` | **Pass** (`100 * 0.15 = 15.0`) |
| Env missing vs. fresh vs. stale (same camera) | Missing: `32.5` (`env=0.0`); Stale severe: `40.0` (`env=7.5`); Fresh severe: `47.5` (`env=15.0`) | **Pass** (`0.5x` attenuation exact) |
| Negative inputs (`occ=-5, dens=-2.0, M=-1.0`) | `O=-0.25, D=-0.571, M=0.0, score=-3.9` | **Minor Gap**: `O` and `D` omit `max(0.0, ...)` lower clamp (safe in prod since `occ >= 0`, but unguarded for negative inputs) |
| Sensor disconnect (`reliability=0.0` after `80.3`) | Drops `80.3 -> 76.2` (`eff_alpha = 0.0525`) | **Pass** (attenuates update rate instead of snapping to `0`) |
| Reproducibility (2 independent instances) | `reproducible_identical = True` | **Pass** |

---

## 3. Code vs. Documentation Inconsistencies Found

1. **"Missing environmental data is never treated as zero risk" (Docstring line 14 vs. numeric `env_contribution = 0.0`):** In `assess_zone`, missing telemetry sets `env_status = "missing"` and appends an explicit reason string (`"Environmental telemetry missing (not treated as zero risk)"`), **but** numerically adds `0.0` points to `raw_score`. The docstring accurately describes the metadata/UI warning semantics, not a non-zero numeric penalty.
2. **Normal-zone `CRITICAL` reachability:** With `wZ + wE = 0.25`, a `normal` zone with calm weather has a theoretical `R_cam` ceiling of `75.0` (which EMA rounding in our 15-step test kept at `74.9` `HIGH`).
