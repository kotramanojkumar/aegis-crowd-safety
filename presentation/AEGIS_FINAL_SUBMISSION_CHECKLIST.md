# Aegis Crowd Safety — Final Academic Submission Checklist

**Project**: Aegis Crowd Safety (B.Tech CSE Final-Year Capstone, VIT Vellore)  
**Baseline Git Checkpoint**: `8b426c0` (Phases 1–7)

---

## 1. Mandatory Submission Items

| # | Item | Repository Path / Evidence | Status | Manual Action Required? |
| :-: | :--- | :--- | :---: | :--- |
| 1 | **Project Report (Draft)** | `REPORT.md` + `presentation/AEGIS_REPORT_AUDIT.md` | Ready (Draft) | Add VIT title page, certificate, declaration, and verify 5 `[CITATION VERIFICATION REQUIRED]` entries before printing/PDF export. |
| 2 | **Final PowerPoint Presentation** | `presentation/AEGIS_FINAL_PRESENTATION.pptx` (22 slides) + `presentation/AEGIS_SPEAKER_NOTES.md` | **Ready** | Review student name/reg-no on Slide 1 if required by panel. |
| 3 | **Source Code** | `edge/`, `backend/`, `dashboard/`, `responder-pwa/`, `eval/`, `sim/`, `tests/`, `models/yolox_nano.onnx` | **Ready** | None (`git status` clean at `8b426c0`, zero secrets). |
| 4 | **README & Installation Guide** | `README.md`, `INSTALL.md`, `docs/WINDOWS_SETUP.md` | **Ready** | None. |
| 5 | **Architecture Diagrams** | `docs/ARCHITECTURE.md` (4 Mermaid diagrams) + Slide 8 diagram | **Ready** | Embed figures into final Word/LaTeX/PDF report if submitting PDF. |
| 6 | **Evaluation Results** | `docs/EVALUATION.md` (measured vs. `SIMULATED` separated) | **Ready** | None. |
| 7 | **Security Findings Register** | `docs/SECURITY_FINDINGS.md` (8 fixed, 3 open Medium: `SEC-007`, `SEC-008`, `SEC-009`) | **Ready** | None. |
| 8 | **Bibliography / References** | `REPORT.md` Section 16 + `eval/LICENSE_REGISTRY.md` | Needs Citation Check | Resolve the 5 `[CITATION VERIFICATION REQUIRED]` academic entries against publisher records. |
| 9 | **Project Screenshots** | Embedded Dashboard screenshot on Slide 18 (`VenueMap` + `CameraWall`) | **Ready** | Optionally capture Responder PWA screenshot during live demo. |
| 10 | **Test Evidence** | `python -m pytest` (`83 passed`), `dashboard` & `responder-pwa` `tsc --noEmit` + `vite build` | **Ready** | Run `python -m pytest -q` live during demo if requested. |
| 11 | **Demo & Backup Instructions** | `presentation/AEGIS_LIVE_DEMO_GUIDE.md`, `presentation/AEGIS_BACKUP_DEMO_PLAN.md` | **Ready** | Dry-run once on the presentation laptop before review. |
| 12 | **Known Limitations (`NOT VERIFIED`)** | `docs/KNOWN_LIMITATIONS.md`, `docs/EVALUATION.md` (12 items), `DELIVERY_SUMMARY.md` | **Ready** | None. |
| 13 | **Git Checkpoint & History** | `8b426c0` (Phase 7) preserving Phases 1–6 (`fc27d6d`, `4c755b2`, `8016d48`, `d6ef154`, `50059d0`, `d6e8f7d`, `b18d10b`, `b868a7f`) | **Ready** | Commit `presentation/` files if you want submission artifacts tracked in Git too. |

---

## 2. Optional Improvements (Post-Capstone / Bonus Polish)

- [ ] Export `REPORT.md` to formatted VIT-template DOCX/PDF with embedded `arch_diagram.png`, `ablation_chart.png`, `los_chart.png`, `eval_charts.png`, and Dashboard screenshots.
- [ ] Install `ruff` and `mypy` locally (`pip install -e ".[dev]"`) and record clean lint/typecheck output.
- [ ] Run a live Docker trial (`infra/docker-compose.yml`) to verify `PostgresPostGISRepository` and `OSRMClient` (`foot.lua`) end-to-end.
- [ ] Remediate open Medium security findings (`SEC-007`, `SEC-008`, `SEC-009`) and migrate `SlidingWindowRateLimiter` to Valkey 8.
