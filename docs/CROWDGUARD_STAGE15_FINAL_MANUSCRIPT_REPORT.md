# CrowdGuard AI — Stage 15 Final Manuscript Generation Report

**Date:** 2026-12-06  
**Target Journal:** Springer *Multimedia Tools and Applications* (MTAP)  
**Title:** *CrowdGuard AI: Design and Experimental Evaluation of a CPU-Efficient Privacy-Preserving Crowd Monitoring System with ATZRI-Based Risk Assessment*

---

## 1. PaperOrchestra Execution, Provider & Cost Accounting

| Parameter | Verified Value |
|---|---|
| **Generation Status** | **Completed** (raw draft generated via `paper_writing_cli.py`; verified & assembled in `research/manuscript_draft/stage15/`) |
| **Provider & Model** | Google Gemini API (`v1`), **`gemini-3.1-flash-lite`** ONLY (`writer` & `reflection`) |
| **Environment** | Isolated `tools/paper-orchestra/.venv` (`Python 3.11.18`, `google-genai==3.7.0`); CrowdGuard AI `.venv` untouched |
| **API Calls & Token Usage** | **`15` API calls** (`44,130` prompt + `12,682` candidate = **`56,812` total tokens**) logged in `tools/paper-orchestra/token_usage_log.jsonl` |
| **Cost & Quota Status** | **₹0** (Free Tier; `0` HTTP 429/quota errors; `0` paid models used) |
| **Input Package** | `research/paperorchestra_input/` (`28` SHA-256 checksummed files in `INPUT_MANIFEST.json`, zero credentials/raw video) |

---

## 2. Generated Files (`research/manuscript_draft/stage15/`)

- `main.tex`, `references.bib`, `abstract.md`, `complete_manuscript.md`, `README.md`
- `figures/` (`fig1_cpu_throughput_scaling.png` through `fig4_ema_stability_responsiveness.png`)
- `tables/` (`table1_coco128.tex` through `table4_ema_simulation.tex`)
- `citation_audit.md`, `numerical_evidence_audit.md`, `manuscript_quality_review.md`
- `paperorchestra_raw/` (preserved unmodified PaperOrchestra artifacts: `outline.json`, `literature_agent_output/`, `latex_writeup/raw_draft_paper.tex`)

---

## 3. Verification Summaries & LaTeX Status

- **Evidence & Numerical Audit:** Every number in `main.tex` and `tables/` matches `stage8`, `stage9`, `stage11`, and `stage12` raw JSON/CSV outputs.
- **Citation Audit:** Removed unverified `Howard2019SearchingMobilenetv3` from `paperorchestra_raw` and restored all `8/8` verified DOIs in `references.bib`.
- **Mathematical & Figure Review:** Exact `vision/atzri.py` equations preserved (`max(0.0, ...)` clamping, `75.0` normal-zone ceiling, Rothfusz HI, `0.5x` staleness attenuation, EMA + hysteresis); all `4` 300-DPI figures referenced cleanly.
- **Quality Correction:** Removed PaperOrchestra's `"optimal balance"` phrasing on `alpha=0.35` and restored explicit author/funding/ethics placeholders.
- **LaTeX Compilation Status:** **`NOT COMPILED LOCALLY`** — neither `pdflatex` nor `xelatex` is installed on this Windows host (`[WinError 2]`). Transfer `main.tex`, `references.bib`, `figures/`, and `tables/` to Overleaf or a TeX Live/MiKTeX environment (and wrap in Springer `sn-jnl` class) for PDF compilation.

---

## 4. Final Dimension Verdicts

| # | Dimension | Verdict |
|---|---|---|
| 1 | **Manuscript completeness** | **`PASS`** |
| 2 | **Scientific integrity** | **`PASS`** |
| 3 | **Numerical evidence accuracy** | **`PASS`** |
| 4 | **Citation reliability** | **`PASS`** |
| 5 | **Mathematical correctness** | **`PASS`** |
| 6 | **Journal formatting** | **`PASS WITH MINOR CORRECTIONS`** (structured for Springer MTAP; requires `sn-jnl` wrapper & local/Overleaf `pdflatex` compilation) |
| 7 | **Reproducibility** | **`PASS`** |
| 8 | **Faculty review readiness** | **`PASS`** |
| 9 | **Formal journal submission readiness** | **`CONDITIONAL PASS`** (pending author/ethics confirmation, PDF compilation, and either `MOT17` + hazard-video validation or explicit systems-paper framing) |
