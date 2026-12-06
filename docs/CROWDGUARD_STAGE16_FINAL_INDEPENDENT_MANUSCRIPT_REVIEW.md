# CrowdGuard AI — Stage 16 Independent Scientific Manuscript Review

**Date:** 2026-12-06  
**Reviewed Draft:** `research/manuscript_draft/stage15/` (`main.tex`, `complete_manuscript.md`, `abstract.md`, `references.bib`, `tables/*.tex`, `figures/*.png`)  
**Target Journal:** Springer *Multimedia Tools and Applications* (MTAP)  
**Review Mode:** Strictly read-only (zero files modified in `stage15/`, `manuscript_package/`, `tools/paper-orchestra/`, or production code; zero API calls made).

---

## 1. Executive Assessment

The Stage 15 manuscript (`main.tex`, `~1,913` words, `216`-word abstract) is **scientifically accurate, numerically faithful to raw experimental JSON/CSV logs, free of prohibited claims, and ready for supervisor review**. All `8` in-text citations match `references.bib`, all `4` 300-DPI figures and `4` LaTeX tables resolve cleanly, and the `tools/paper-orchestra/` patches strictly enforced `gemini-3.1-flash-lite` (`v1`, `₹0`, fail-fast). However, for **formal Springer MTAP submission**, the draft requires expansion into a full-length article (`sn-jnl` document class, full Rothfusz polynomial in Section 5.2, real author/ethics/funding metadata, `pdflatex` PDF compilation, and resolution or explicit scoping of `MOT17` and real-world hazard video gaps).

---

## 2. Detailed Findings

### 2.1 Content & Claim Audit
- **Prohibited Claims Check:** **Pass.** Zero claims of `MOT17` tracking accuracy (`MOTA/IDF1/HOTA`), real-world hazard recall, `PredictiveCongestionEngine` superiority (explicitly excluded in Abstract & Discussion), universal PyTorch superiority, guaranteed crowd safety, or external legal GDPR/DPDP certification.
- **Synthetic vs. Real Separation:** **Pass.** Stage 11.2 (`10` synthetic scenarios) is explicitly labelled *controlled mechanistic ablation*, Stage 11.3 (`9` benign windows, `1` annotator) reports specificity `1.0000` with hazard sensitivity marked `NOT EVALUATED`, and Stage 12.5 EMA results are framed as isolated simulation.

### 2.2 Numerical Verification (Against Raw JSON/CSV)
Every number in `main.tex` and `tables/table1`–`table4.tex` matches raw artifacts (`stage8_2_4_8_coco128_results.json`, `stage9_1_coco126_audit.json`, `stage11_2_atzri_ablation.json`, `stage11_3_video_eval.json`, `stage11_4_cpu_benchmarks.json`, `stage12_5_ema_simulation.json`, `stage12_3_recomputed_stats.json`):
- **Rounding Note (Not an Error):** `table2_cpu_scaling.tex` reports `2`-decimal means/SDs (`15.97 ± 1.76`) consistent with `stage11_4_cpu_benchmarks.json` (`15.967 ± 1.758`).

### 2.3 Mathematical Verification (Against `vision/atzri.py`)
- **Verified:** All `7` camera factors (`O, D, M, F, Z, E, P`), Stage 13 `max(0.0, ...)` lower-bound clamping on `O` and `D`, weights (`0.20..0.10`, `w_env=0.15`), `normal`-zone `75.0` ceiling, `0.7*max + 0.3*mean` environmental compounding, `0.5x` staleness attenuation, EMA (`alpha=0.35 * clamp(rel, 0.15, 1.0)`), and `3`-pt hysteresis (`22/25, 47/50, 72/75`) match `vision/atzri.py`.
- **Mathematical Omission (Minor):** Section 5.2 of `main.tex` describes the Rothfusz Heat Index condition ($T_C \ge 26.7^\circ\text{C}, RH \ge 40\%$) in prose rather than writing out the 9-term Rothfusz polynomial present in `research/manuscript_package/atzri_formulation.md`.

### 2.4 Literature, Figure & Table Audit
- **Citations:** `8/8` in-text `\cite{...}` keys match `8/8` entries in `references.bib`; `0` missing, `0` uncited, `0` unverified citations (removed `Howard2019SearchingMobilenetv3` stays excluded).
- **Figures & Tables:** All `4` PNGs (`figures/fig1..fig4.png`) and `4` tables (`tables/table1..table4.tex`) exist, have `0` unresolved `\ref{...}` labels, and match raw data.

### 2.5 PaperOrchestra Patch Audit (`git -C tools/paper-orchestra diff`)
- `methods/paper_writer.py`: `max_n_tries = 1` (prevents multi-attempt retry loops).
- `methods/agents/literature_review_agent.py`: replaced hardcoded `gemini-3-flash-preview` + `google_search_tool` with `self.model_name` (`gemini-3.1-flash-lite`).
- `utils/gemini_utils.py`: sets `api_version="v1"`, enforces `model_name == "gemini-3.1-flash-lite"`, logs token counts (`token_usage_log.jsonl`), and fails fast without retry on `429/resource_exhausted/quota/billing/404/403/401`. Zero credential exposure.

### 2.6 Springer Formatting & Writing Quality Issues
1. **Document Class:** Uses `\documentclass[11pt,a4paper]{article}` + `natbib` (`unsrtnat`) instead of official Springer Nature `\documentclass[sn-mathphys-num]{sn-jnl}`.
2. **Manuscript Length:** At `~1,913` words, `main.tex` is a concise executive draft rather than a full `5,000–8,000`-word MTAP journal manuscript (Related Work, System Architecture, and Discussion can be expanded).
3. **Placeholders & Compilation:** Author/affiliation/funding/ethics/data-availability placeholders remain, and `pdflatex` is not installed locally (`PDF` not compiled).

---

## 3. Required Corrections Before Journal Submission

1. Transfer `main.tex` into Springer Nature's official `sn-jnl` LaTeX template (`sn-mathphys-num`).
2. Add the explicit 9-term Rothfusz Heat Index polynomial to Section 5.2.
3. Expand Related Work, System Architecture (include Mermaid-derived architecture figure if desired), and Discussion for full journal depth, and consider adding a compact LaTeX summary table for Privacy/Regression (`116/116` pytest, `5/5` Vitest).
4. Replace all `[Author]`, `[Funding]`, `[Competing Interests]`, and `[Ethics Approval]` placeholders and compile via Overleaf / TeX Live to verify layout and table widths.

---

## 4. Final Verdicts (10 Dimensions)

| # | Dimension | Verdict |
|---|---|---|
| 1 | **Scientific accuracy** | **`PASS`** |
| 2 | **Numerical integrity** | **`PASS`** |
| 3 | **Mathematical correctness** | **`PASS WITH MINOR CORRECTIONS`** (add explicit Rothfusz polynomial to `main.tex` Section 5.2) |
| 4 | **Literature reliability** | **`PASS`** |
| 5 | **Manuscript completeness** | **`PASS WITH MINOR CORRECTIONS`** (concise `~1,913`-word draft; expand prose for full journal length) |
| 6 | **Academic writing quality** | **`PASS`** |
| 7 | **Figure and table quality** | **`PASS`** |
| 8 | **Springer formatting** | **`CONDITIONAL PASS`** (requires `sn-jnl` wrapper, resolved placeholders, and external `pdflatex` compilation) |
| 9 | **Supervisor review readiness** | **`PASS`** |
| 10 | **Journal submission readiness** | **`CONDITIONAL PASS`** |

**Conclusion:** The Stage 15 manuscript is **scientifically defensible and ready for immediate supervisor review**, and requires `sn-jnl` formatting, prose expansion, placeholder completion, PDF compilation, and gap scoping (`MOT17` / hazard video) before formal Springer MTAP submission.
