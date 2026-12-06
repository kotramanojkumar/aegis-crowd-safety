# Stage 18.2 — Official Springer Nature Template Verification

**Date:** 2026-12-06  
**Official Support Page:** `https://www.springernature.com/gp/authors/campaigns/latex-author-support`  
**Official Overleaf Mirror:** `https://www.overleaf.com/gallery/templates/springer-nature-latex-template/ryldmrtvhcdh`

- **Template Structure Verified:** `sn-jnl.cls` with `sn-mathphys-num` option, `\title[short]{full}`, `\author*[1]{\fnm{...}\sur{...}}\email{...}`, `\affil*[1]{\orgdiv{...}\orgname{...}\orgaddress{...}}`, `\abstract{...}`, `\keywords{...}`, `\backmatter`, `\bmhead{Acknowledgments}`, itemized `\section*{Declarations}`, and `\bibliography{references}`.
- **Local Class File Availability:** `springernature.com` did not expose a direct unauthenticated `.zip` URL to `urllib`, and CTAN mirrors returned `404`/`403` for `sn-jnl.zip`. Therefore, `sn-jnl.cls` is **not bundled locally** in `stage18/`; compilation on Overleaf using the official Springer Nature LaTeX Template provides `sn-jnl.cls` and `sn-mathphys-num.bst` natively.
