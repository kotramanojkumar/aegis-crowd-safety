# Stage 17 Springer Nature (`sn-jnl`) Format Audit

**Date:** 2026-12-06  
**Target Journal:** Springer Nature — *Multimedia Tools and Applications* (MTAP)

| Element | Implementation in `stage17/main.tex` | Status |
|---|---|---|
| Document class | `\documentclass[pdflatex,sn-mathphys-num]{sn-jnl}` | **Aligned** (requires `sn-jnl.cls` on Overleaf / TeX Live) |
| Author / Affiliation macros | `\author*[1]{\fnm{...} \sur{...}}\email{...}`, `\affil*[1]{\orgdiv{...}\orgname{...}\orgaddress{...}}` | **Aligned** (placeholders preserved) |
| Abstract & Keywords | `\abstract{...}` (`216` words `<= 250`), `\keywords{...}` | **Aligned** |
| Backmatter & Declarations | `\backmatter`, `\bmhead{Acknowledgments}`, `\section*{Declarations}` (Funding, Competing Interests, Ethics, Consent, Data Availability, Author Contributions) | **Aligned** (placeholders preserved) |
| Bibliography | `\bibliography{references}` with `sn-mathphys-num` | **Aligned** |
| Local PDF Compilation | **Not compiled** (`pdflatex` / `sn-jnl.cls` not installed locally) | **External compilation required** |
