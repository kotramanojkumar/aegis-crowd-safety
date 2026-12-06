# Stage 19.1 — Environment and Template Validation

**Date:** 2026-12-06  
**Inspected Source:** `research/manuscript_draft/stage18/` (`main.tex`, `references.bib`, `figures/`, `tables/`, `README.md`)

- **Cross-Reference & Asset Integrity:** `8/8` `\cite{...}` keys match `references.bib`; `4/4` figures (`fig1`–`fig4.png`) and `6/6` tables (`table1`–`table6.tex`) exist; `0` unresolved `\ref{...}` labels.
- **Official Springer Template Check (`sn-jnl` / `sn-mathphys-num`):** `main.tex` uses `\documentclass[pdflatex,sn-mathphys-num]{sn-jnl}` and official Springer metadata/declaration macros.
- **Template Acquisition Blocker:** `https://www.springernature.com/gp/authors/campaigns/latex-author-support` did not expose a direct unauthenticated `.zip` URL via `urllib`, and CTAN mirrors returned `404`/`403` for `sn-jnl.zip`. Per Stage 19 rules, no unofficial or fabricated `sn-jnl.cls` was created locally; Overleaf's official Springer Nature template (`https://www.overleaf.com/gallery/templates/springer-nature-latex-template/ryldmrtvhcdh`) supplies `sn-jnl.cls` and `sn-mathphys-num.bst`.
