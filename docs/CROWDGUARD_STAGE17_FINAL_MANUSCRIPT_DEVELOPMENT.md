# CrowdGuard AI — Stage 17 Final Manuscript Development Report

**Date:** 2026-12-06  
**Output Directory:** `research/manuscript_draft/stage17/`  
**Target Journal:** Springer Nature — *Multimedia Tools and Applications* (`sn-jnl`, `sn-mathphys-num`)  
**API Expenditure:** **₹0** (zero Gemini API calls, zero PaperOrchestra runs)

---

## 1. Sections Expanded & Technical Additions

Transformed the `~1,913`-word Stage 15 executive draft into a full-length, Springer `sn-jnl`-formatted manuscript (`main.tex`, `2,989` whitespace-delimited words/tokens excluding the `6` external `tables/*.tex` files, across `11` numbered sections + `Abstract` + `Backmatter/Declarations` + `References`):
- **Expanded Sections:** Introduction (three deployment barriers), Related Work (three critical subsections comparing CSRNet, DM-Count, CrowdHuman, ByteTrack, Farnebäck, Chakole et al., Stanciu et al., and Cerberus), Research Problem & Contributions (`RQ1–RQ4` + evidence separation), System Architecture (two detailed subsections covering 6 ingestion modes, `FrameRingBuffer`, YOLOv8n+ByteTrack, polygon zones/tripwires, Farneback optical flow, `AdaptiveCameraScheduler`, SQLite WAL, and Responder PWA), Experimental Methodology (6 isolated protocols), Results, Discussion (`N=4` vs. `N=6`, shipped-default ONNX scope, `75.0` normal-zone ceiling, EMA lag vs. optimality), Privacy/Ethics/Governance, Limitations, and Conclusion.
- **Mathematical Addition:** Added the **exact 9-term Rothfusz Heat Index polynomial** (`Eqs. 9–10`) verbatim from `vision/atzri.py` (`compute_heat_index_c`) alongside all `7+1` equations, Stage 13 `max(0.0, ...)` clamping, `0.5x` staleness attenuation, EMA, and hysteresis.
- **Tables & Figures:** Included all `4` verified 300-DPI PNGs (`fig1`–`fig4.png`) and expanded from `4` to `6` LaTeX tables (`table1_coco128.tex` through `table6_claim_matrix.tex`).

---

## 2. Verification Summary

- **Numerical Verification:** All numbers in `main.tex` and `table1`–`table6.tex` trace identically to raw Stage 8, 9, 11, 12, and 13 artifacts (`numerical_evidence_audit.md`).
- **Mathematical Verification:** Verified line-by-line against `vision/atzri.py` (`mathematical_verification.md`).
- **Citation Verification:** `8/8` in-text `\cite{...}` keys match `8/8` BibTeX entries in `references.bib`; `0` missing, `0` uncited, `0` unverified citations (`citation_audit.md`).
- **Springer Formatting & Compilation Status:** Formatted with `\documentclass[pdflatex,sn-mathphys-num]{sn-jnl}`, `\author*`, `\affil*`, `\abstract`, `\keywords`, `\backmatter`, `\bmhead{Acknowledgments}`, and itemized `\section*{Declarations}`. **`pdflatex` and `sn-jnl.cls` are not installed locally**, so PDF compilation was not executed locally (`springer_format_audit.md`).
- **Remaining Placeholders:** `[Author 1–3 Placeholder]`, `[Department/Institution/City/Country]`, `[corresponding.author@institution.edu]`, `[Acknowledgments]`, `[Funding]`, `[Competing Interests]`, `[Ethics Approval]`, `[Consent]`, `[Data Availability]`, and `[Author Contributions]`.

---

## 3. Supervisor Review Recommendation

**Status:** **`READY FOR SUPERVISOR REVIEW`**  
Upload `research/manuscript_draft/stage17/` to Overleaf (selecting Springer Nature's `sn-jnl` template) after supervisor sign-off to compile the PDF and replace the author/declaration placeholders.
