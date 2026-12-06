# Stage 13.2 — Normal-Zone 75-Point Risk Ceiling Assessment

**Date:** 2026-12-06  
**Audited Source:** [atzri.py](file:///C:/Users/manoj/Desktop/HACKATHON/vision/atzri.py#L103-L220)  
**Boundary Test:** [test_stage13_atzri_validation.py](file:///C:/Users/manoj/Desktop/HACKATHON/tests/backend/test_stage13_atzri_validation.py) (`test_atzri_normal_zone_camera_ceiling_is_75`)

---

## 1. Origin of the Ceiling

In `ATZRIWeights`, primary weights sum to `1.00`:
$$w_D (0.20) + w_O (0.18) + w_M (0.15) + w_F (0.12) + w_Z (0.18) + w_E (0.07) + w_P (0.10) = 1.00$$
However, two indicators are **zone-type gated**:
- `Z = 1.0` only when `zone_type in ("restricted", "danger")` and `occupancy > 0` (`wZ = 0.18`).
- `E = min(1.0, O * (0.5 + 0.5 * F))` only when `zone_type in ("entry_exit", "emergency")` (`wE = 0.07`).

Consequently, for `zone_type == "normal"`, $Z = 0$ and $E = 0$ always, capping $R_{\text{cam}}$ at:
$$\max_{\text{normal}} R_{\text{cam}} = 100 \times (1.00 - 0.18 - 0.07) = 75.0$$

---

## 2. Classification & Operational Implications

- **Intentional Structural Property (Not Modified):** The ceiling is a direct consequence of fixed global weights reserving `25` points for restricted-area intrusion (`Z`) and exit bottlenecks (`E`).
- **Effect on `CRITICAL` (`>= 75.0`):**
  - In a `normal` zone **without** environmental stress (`Env = 0.0`), $R_{\text{cam}}$ reaches at most `75.0` (and with `round(..., 1)` EMA updates from `0`, `74.9` in Stage 12.1 and `75.0` after `20` steps in `test_atzri_normal_zone_camera_ceiling_is_75`), meaning `normal` zones virtually never enter `CRITICAL` from camera signals alone unless `Env > 0` pushes `raw_score` above `75.0` (up to `90.0`).
  - In `entry_exit`/`emergency` zones, max $R_{\text{cam}} = 82.0$ (`+15.0 Env = 97.0`).
  - In `restricted`/`danger` zones, max $R_{\text{cam}} = 93.0$ (`+15.0 Env = 100.0`).
- **Decision:** Weights and thresholds are **preserved unchanged** per Stage 13 rules, and this ceiling is documented explicitly for operational and paper interpretation.
