# Stage 18.1 — Independent Scientific Verification

**Date:** 2026-12-06  
**Verified Manuscript:** `research/manuscript_draft/stage17/` (`main.tex`, `complete_manuscript.md`, `abstract.md`, `references.bib`, `tables/table1`–`table6.tex`, `figures/fig1`–`fig4.png`)

1. **Numerical Verification:** Every number in `main.tex` and `table1`–`table6.tex` matches raw Stage 8, 9, 11, 12, and 13 JSON/CSV files (`COCO128` `126` images/`254` boxes, `AP50=0.6360`, `MAE=0.5952`, `13.15 FPS`; CPU `15.97±1.76` to `30.72±2.38 FPS`, `onnx_n1=5.16±0.25 FPS`, Welch `t=13.605`; ATZRI Config `G` `6/6` scenarios, `31->0` stale FP, `7.33`-step lag; benign `9/9` specificity `1.0000`; EMA `0.450` SD ratio, `25->1` flips, `+1/+5` step lag; `116/116` pytest, `5/5` Vitest).
2. **Mathematical Verification (Rothfusz Polynomial):** Programmatic check confirmed all `9` Rothfusz coefficients (`-42.379`, `2.04901523`, `10.14333127`, `-0.22475541`, `-0.00683783`, `-0.05481717`, `0.00122874`, `0.00085282`, `-0.00000199`), thresholds (`T_C >= 26.7`, `RH >= 40.0`), `0.7*max + 0.3*mean` `Env` compounding, `0.5x` staleness attenuation, `75.0` normal-zone ceiling, Stage 13 `max(0.0, ...)` clamping on `O/D`, EMA (`0.35`), and `3`-pt hysteresis match `vision/atzri.py` verbatim.
3. **Claims, Citations, Figures & Limitations:** `8/8` citations resolve via `doi.org`; `4/4` figures and `6/6` tables resolve with `0` missing labels; all `8` limitations and `PredictiveCongestionEngine` exclusion are preserved.
