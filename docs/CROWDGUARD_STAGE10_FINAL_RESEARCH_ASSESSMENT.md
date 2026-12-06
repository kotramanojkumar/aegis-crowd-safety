# CROWDGUARD AI — STAGE 10 FINAL RESEARCH ASSESSMENT

**Date:** 2026-12-06  
**Project:** CrowdGuard AI — *AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System*  
**Context:** B.Tech CSE Capstone (3 students, 16 weeks, ₹0 budget, Intel Core i7-1360P CPU-only).

---

## 1. Comprehensive Position Summary
1. **What CrowdGuard AI genuinely contributes:** An end-to-end, CPU-efficient, zero-persistence privacy-preserving crowd monitoring and emergency response platform integrating YOLOv8n + ByteTrack, Farneback per-zone flow, ATZRI 7+1 multi-signal risk scoring, bounded anti-starvation scheduling, 9-role multi-venue RBAC, and Responder PWA/token dispatch.
2. **Technically implemented:** Full FastAPI + React 19/TypeScript + SQLite WAL stack, 42-table Alembic-synced schema, RTSP bounded shutdown, all vision/ATZRI/scheduler/dispatch modules.
3. **Experimentally verified:** `113/113` backend/system pytest, `5/5` Vitest, `COCO128` paired `126`-image detection & counting (`AP50=0.6360`, `MAE=0.5952`, `13.15 FPS` inf-only), PyTorch vs ONNX CPU trade-offs (`1.94×` faster PyTorch), `n=5` CPU scalability trials, physical USB webcam (`14.1 FPS`), low-density video `0` false ATZRI emergencies, and `112`-step chronological predictive baseline comparison (negative result).
4. **Simulated only:** ATZRI 6-config hazard ablations (`59.9 HIGH` vs `40.0 MODERATE` sub-capacity counterflow).
5. **Unvalidated:** `MOT17` tracking (`HOTA/IDF1/MOTA`), dense crowd counting (`ShanghaiTech/UCF-QNRF`), large pedestrian detection (`CrowdHuman`/`COCO val2017`), real-world emergency/stampede prediction, PostgreSQL runtime, Web Push delivery.
6. **Genuinely novel:** Non-diluting additive ATZRI 7+1 + environmental staleness-attenuated coupling integrated with zero-persistence RAM-only analytics and priority-aging bounded CPU scheduling.
7. **Not novel:** Standard YOLOv8n/ByteTrack, weighted linear scoring, EMA/hysteresis, RBAC/JWT CRUD, and the current `PredictiveCongestionEngine` (inferior to 10-step linear trend & persistence).
8. **Strongest primary direction:** **CPU-Efficient, Privacy-Preserving Real-Time Crowd Monitoring & Multi-Signal Temporal Risk Assessment**.
9. **Supporting contributions:** (1) Zero-Persistence RAM-Only Privacy Architecture; (2) Integrated P1–P4 Incident & One-Time-Token Responder Dispatch.
10. **Remaining critical experiments:** `MOT17` ByteTrack evaluation + 2-annotator human-labelled crowd-risk video evaluation (+ optional `COCO val2017` / `CrowdHuman` detection).
11. **Recommended publication venue:** **Springer *Multimedia Tools and Applications* (MTAP)** (Strongest fit, \$0 subscription route) or **Springer *Peer-to-Peer Networking and Applications* (PPNA)** (Moderate fit if framed around distributed edge-to-control-room streaming & privacy, \$0 subscription route) or **IEEE Access** (\$2,160 OA APC).
12. **Overall publication readiness:** **PARTIAL** — ready for a strong B.Tech capstone thesis/conference workshop now, and ready for Springer MTAP/PPNA submission once `MOT17` tracking + human-labelled crowd-risk video experiments are completed.

---

## 2. Dimension Verdicts

| Dimension | Verdict | Evidence Basis |
| :--- | :---: | :--- |
| **Software Maturity** | **STRONG** | `113/113` pytest, `5/5` Vitest, `42/42` Alembic schema sync, bounded RTSP shutdown, `462.38 kB` code-split build |
| **Experimental Maturity** | **PARTIAL** | Ground-truth `COCO128` (`126` imgs) + `112`-step predictive + `n=5` CPU + USB webcam verified; `MOT17` & real-hazard video missing |
| **Research Novelty** | **MODERATE** | Novel systems + non-diluting ATZRI env/motion composition; individual primitives & predictive heuristic are standard |
| **Reproducibility** | **STRONG** | Saved configs (`reproducibility_config.json`), deterministic scripts, raw CSV/JSON, data-generated charts |
| **Publication Readiness** | **PARTIAL** | Needs `MOT17` + human-labelled crowd-risk video eval before full journal submission (`MTAP` / `PPNA`) |
