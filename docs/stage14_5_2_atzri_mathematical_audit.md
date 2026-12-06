# Stage 14.5.2 — ATZRI Mathematical Audit

**Date:** 2026-12-06  
**Audited Code:** `vision/atzri.py` (lines `1–309`)  
**Audited Docs:** `docs/stage14_5_atzri_mathematical_formulation.md`, `research/manuscript_package/atzri_formulation.md`

---

## 1. Line-by-Line Verification Against `vision/atzri.py`

| Element | `vision/atzri.py` | `docs/stage14_5_...md` | `research/manuscript_package/atzri_formulation.md` | Status |
|---|---|---|---|---|
| `7` camera factors (`D,O,M,F,Z,E,P`) | L196–L205 | Exact match | Exact match | **Verified** |
| Lower-bound clamp on `O, D` (`max(0.0, ...)`) | L196–L197 | Exact match | Exact match | **Verified** |
| Weights (`0.20,0.18,0.15,0.12,0.18,0.07,0.10`, `env=0.15`) | L105–L112 | Exact match | Exact match | **Verified** |
| `normal`-zone `R_cam <= 75.0` ceiling | L200–L201 | Explained | Noted (`= 75.0`) | **Verified** |
| Rothfusz Heat Index & `0.7*max + 0.3*mean` `Env` | L22–L100 | Exact match | **Abbreviated** (defers to `stage14_5` doc) | **Minor Gap** |
| `0.5x` staleness attenuation & missing `0.0` | L213–L217 | Exact match | Exact match | **Verified** |
| EMA (`alpha_eff = 0.35 * max(0.15, min(1, rel))`) & `3`-pt hysteresis | L162–L176, L223–L230 | Exact match | Exact match | **Verified** |

---

## 2. Discrepancy / Recommendation

- **No mathematical errors** exist in `docs/stage14_5_atzri_mathematical_formulation.md`.
- **Minor Package Recommendation:** `research/manuscript_package/atzri_formulation.md` is a condensed summary that omits the explicit Rothfusz Heat Index (`HI_C`) and `Env = min(1.0, 0.7*max + 0.3*mean)` equations, deferring to `docs/stage14_5_atzri_mathematical_formulation.md`. Before passing the standalone `research/manuscript_package/` folder to PaperOrchestra, copy those 4 lines into `atzri_formulation.md` so the package is 100% self-contained.

**Verdict:** **`PASS WITH MINOR CORRECTIONS`**
