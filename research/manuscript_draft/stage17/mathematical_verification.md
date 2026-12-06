# Stage 17 Mathematical Verification

**Date:** 2026-12-06  
**Verified Against:** `vision/atzri.py` (lines `22–232`)

- **7 Primary Factors (`O, D, M, F, Z, E, P`):** Exact match including Stage 13 `max(0.0, ...)` lower-bound clamping on `O` and `D`.
- **Weights & Ceiling:** Exact match (`0.20, 0.18, 0.15, 0.12, 0.18, 0.07, 0.10`, `w_env=0.15`); `normal`-zone `75.0` ceiling documented.
- **Rothfusz Heat Index (Eqs. 9–10):** Exact 9-term polynomial from `compute_heat_index_c` (`T_C >= 26.7°C`, `RH >= 40.0%`) verified term-by-term.
- **Compounding, Staleness, EMA & Hysteresis (Eqs. 11–13):** Exact match (`0.7*max + 0.3*mean`, `gamma=0.5`, `alpha=0.35 * max(0.15, min(1.0, r))`, `22/25, 47/50, 72/75`).
