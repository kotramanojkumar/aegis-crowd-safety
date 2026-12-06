# Stage 19.2 — LaTeX Compilation Environment Report

**Date:** 2026-12-06

| Tool | Local Status (`shutil.which`) |
|---|---|
| `pdflatex` | `None` (Not installed) |
| `xelatex` | `None` (Not installed) |
| `latexmk` | `None` (Not installed) |
| `bibtex` | `None` (Not installed) |
| `biber` | `None` (Not installed) |
| `tectonic` | `None` (Not installed) |

- **Disk Space:** `106.79 GB` free on `C:\`.
- **Installation Assessment:**
  1. **Overleaf (`sn-jnl` Official Template — Recommended):** Zero local disk footprint (~`0` MB), includes official `sn-jnl.cls` and `sn-mathphys-num.bst` natively, and requires user-authorized manual upload (never auto-uploaded without permission).
  2. **Local TeX Live / MiKTeX (~`4–7 GB` full / `~300 MB` basic + on-the-fly package downloads):** Not silently installed per Stage 19 rules.
  3. **Lightweight Tectonic (~`100 MB`):** Would still require fetching Springer's `sn-jnl.cls` and CTAN packages dynamically and was not installed.
- **Guide:** Exact step-by-step Overleaf upload and compilation instructions are provided in [research/manuscript_draft/stage19/README.md](file:///C:/Users/manoj/Desktop/HACKATHON/research/manuscript_draft/stage19/README.md).
