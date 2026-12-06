# PaperOrchestra Drafting Instructions (Mandatory Constraints)

When supplying `research/manuscript_package/` to Google Research PaperOrchestra for drafting, enforce all **12 rules** strictly:

1. **Use only verified evidence in this package.** Do not pull unverified numbers from memory or superseded earlier drafts.
2. **Never invent experimental metrics.** Use only exact figures from `results_tables.md` and `docs/stage14_7_final_results_tables_figures.md`.
3. **Never invent references or DOIs.** Cite only the `8` verified references in `verified_references.md`.
4. **Never claim real-world hazard detection sensitivity.** Stage 11.3 evaluated `9` benign `1.0 s` windows (`0` hazard clips); sensitivity/recall/F1 on real emergencies are `NOT VALIDATED`.
5. **Never claim `MOT17` tracking performance.** `MOT17` was `NOT EVALUATED` due to the `5.86 GB` monolithic archive; do not report MOTA, IDF1, or HOTA.
6. **Never claim `PredictiveCongestionEngine` is superior.** It underperformed `Persistence` and `10-Step Linear Trend` baselines and is excluded from defended contributions.
7. **Clearly distinguish synthetic experiments from real-world evaluation.** Label Stage 11.2 (`10` scenarios) explicitly as **controlled mechanistic ablation** with algorithm-coupled labels.
8. **Explain the CPU-specific nature of benchmark findings.** State that `15.97`–`30.72 FPS` and the `3.09x` PyTorch vs. default ONNX comparison apply only to the tested `Intel Core i7-1360P` CPU and shipped default runtime settings.
9. **Explain privacy as application-level architectural evidence.** Distinguish verified RAM-only `FrameRingBuffer` and zero-biometric code controls from unverified external pen-testing or formal GDPR/DPDP legal certification.
10. **Preserve the limitations and threats-to-validity section.** Include every item from `limitations.md` without softening negative findings.
11. **Use only the verified figures and captions.** Reference `docs/figures/manuscript/fig1`–`fig4.png` (`fig3` updated at 300 DPI).
12. **Avoid claiming that individual standard algorithms are novel.** Frame YOLOv8n, ByteTrack, Farneback optical flow, EMA, and RBAC as standard building blocks combined into an **applied systems and privacy-by-design contribution**.
