# CrowdGuard AI — Stage 19 Springer Submission Package

**Target Journal:** Springer Nature — *Multimedia Tools and Applications* (MTAP)  
**Document Class:** `\documentclass[pdflatex,sn-mathphys-num]{sn-jnl}`  

## Contents
- `main.tex`: Complete verified manuscript (identical scientific content to Stage 18).
- `references.bib`: `8` verified BibTeX entries (`0` missing, `0` uncited).
- `figures/`: `4` verified 300-DPI PNGs (`fig1`–`fig4.png`).
- `tables/`: `6` verified LaTeX tables (`table1`–`table6.tex`).

## Manual Overleaf Compilation Instructions (Since Local TeX / `sn-jnl.cls` Is Absent)
1. Open the official Springer Nature LaTeX template on Overleaf:  
   `https://www.overleaf.com/gallery/templates/springer-nature-latex-template/ryldmrtvhcdh`
2. Click **Open as Template** (this provides official `sn-jnl.cls`, `sn-mathphys-num.bst`, and Springer support files).
3. Replace the template's `sn-article.tex` (or `main.tex`) with `research/manuscript_draft/stage19/main.tex`.
4. Upload `references.bib`, the `figures/` folder (`4` PNGs), and the `tables/` folder (`6` `.tex` files) preserving relative paths (`figures/...`, `tables/...`).
5. Set Overleaf compiler to **pdfLaTeX** (`main.tex`), compile, and inspect the generated PDF page-by-page (especially the Rothfusz polynomial in Section 5.2 and `table1`–`table6`).
6. Replace all `[Placeholder]` entries in front matter and `\section*{Declarations}` after supervisor/author confirmation.
