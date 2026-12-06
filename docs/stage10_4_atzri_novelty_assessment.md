# Stage 10.4 — ATZRI Research Novelty Assessment

**Implementation Audited:** `vision/atzri.py` (`ATZRIEngine`, `ATZRIWeights`, `EnvironmentSignal`), `vision/motion.py` (`PerZoneMotionAnalyzer`).

---

## 1. Exact Mathematical Formulation
- **7 Camera Indicators (`[0, 1]`):** `D` (density/limit), `O` (occupancy/max), `M` (optical-flow anomaly), `F` (1 - circular mean resultant `r_bar` directional inconsistency), `Z` (restricted/danger zone intrusion), `E` (exit congestion `O*(0.5+0.5*F)`), `P` (temporal persistence over `window_size=15` steps where `score >= 40`).
- **Weighted Camera Risk:** `R_cam = 100 * (0.20D + 0.18O + 0.15M + 0.12F + 0.18Z + 0.07E + 0.10P)`.
- **Non-Double-Counted Environmental Risk (`Env in [0, 1]`):** Fuses Heat Index / Apparent Temp (`27–42°C`), US AQI (`50–250`), and WMO weather codes via `0.7*max + 0.3*mean`, attenuated by `0.5×` if stale and `0.0×` if missing (`R_raw = min(100, R_cam + 15 * Env * freshness)`).
- **Smoothing & Hysteresis:** EMA with reliability-damped alpha `0.35 * clamp(rel, 0.15, 1.0)` and 3-point hysteresis (`22/25`, `47/50`, `72/75`).
- **Complexity:** `O(P_zone)` per frame for Farneback flow (`flow_width=240`) + `O(1)` per zone for ATZRI arithmetic.

---

## 2. Novelty Assessment
- **What is NOT mathematically novel:** Weighted linear index aggregation, EMA smoothing, and hysteresis are standard control/decision-fusion primitives.
- **Where the defensible research contribution lies (Combinations A + C + D + E):**
  1. **Additive non-diluting environmental coupling with explicit staleness attenuation:** Unlike multiplicative or zero-imputed fusion, calm weather cannot dilute critical camera risk (`R_cam`), and missing/stale environmental telemetry never masquerades as zero risk.
  2. **Sub-capacity counterflow sensitivity:** Combining macro Farneback directional dispersion (`1 - r_bar`) with occupancy and zone semantics elevates risk (`59.9 HIGH` vs `40.0 MODERATE` occupancy-only) without requiring biometric Re-ID.
  3. **Transparent component attribution:** Every score outputs exact factor-level `reasons` and `breakdown`.
- **Gap:** Without independent ground-truth labels of real hazardous crowd scenes, ATZRI's weights (`0.20, 0.18, ...`) are heuristic rather than empirically calibrated—so it must be presented as an **explainable multi-signal risk index**, not a validated stampede predictor.
