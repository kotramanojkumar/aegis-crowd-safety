# Stage 13.1 — ATZRI Negative-Input Correction

**Date:** 2026-12-06  
**Modified Production File:** [atzri.py](file:///C:/Users/manoj/Desktop/HACKATHON/vision/atzri.py#L196-L197)  
**New Verification Tests:** [test_stage13_atzri_validation.py](file:///C:/Users/manoj/Desktop/HACKATHON/tests/backend/test_stage13_atzri_validation.py)

---

## 1. Root Cause Investigation

In Stage 12.1, direct calls to `ATZRIEngine.assess_zone()` with negative inputs (`occupancy=-5`, `density_sqm=-2.0`) produced `O = -0.25`, `D = -0.571`, and `score = -3.9`.
- **Upstream Vision Pipeline:** `PersonTracker` counts and `ZoneMetrics` occupancy/density are always non-negative (`>= 0`), so negative values do not occur in normal camera pipelines.
- **Direct API Boundary Defect:** `vision/atzri.py` clamped `M` and `F` to `[0.0, 1.0]` (`max(0.0, min(1.0, ...))`), whereas `O` and `D` only applied an upper bound `min(1.0, ...)` without `max(0.0, ...)`.

---

## 2. Minimal Targeted Correction

In `vision/atzri.py` (lines `196–197`), lower-bound clamping was added to `O` and `D`:
```python
O = max(0.0, min(1.0, occupancy / max(1, max_occupancy)))
D = max(0.0, min(1.0, (density_sqm / max(0.1, density_limit)))) if density_sqm is not None else O
```

- **Preserved Invariants:** All weights (`wD..wP`, `env_weight`), environmental calculations, `0.5x` staleness attenuation, EMA (`alpha=0.35`), hysteresis (`22/25, 47/50, 72/75`), and all valid non-negative inputs remain **100% unchanged**.

---

## 3. Unit Test Coverage (`test_stage13_atzri_validation.py` — `3 passed`)

Verified: negative `O` (`-5`), negative `D` (`-2.0`), zero inputs, normal values (`score=32.5, MODERATE`), maximum values, out-of-range upper inputs (`999`), missing `density_sqm=None` / `environment=None`, and invalid zero divisors (`max_occupancy=0, density_limit=0.0`).
