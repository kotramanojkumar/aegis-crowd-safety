# Stage 14.2 — Research Problem and Motivation

**Date:** 2026-12-06

---

## 1. Established Research & Engineering Challenges

1. **Privacy Risks in Video-Based Crowd Monitoring:** Conventional CCTV and edge-cloud pipelines often store raw video frames, run facial recognition, or extract cross-camera re-identification (Re-ID) embeddings, creating biometric surveillance and data-retention risks.
2. **Computational Constraints of CPU-Only Deployment:** Many dense crowd-counting models (e.g., VGG-16-based CSRNet) and multi-stream trackers require dedicated GPUs, making them inaccessible for low-budget or commodity CPU-only deployments (`Intel Core i7-1360P`, `0` discrete GPUs).
3. **Limitations of Occupancy-Only Risk Assessment:** Raw headcount thresholds fail to distinguish calm open-concourse crowds from sub-capacity counterflow bottlenecks, restricted-zone intrusions, or severe thermal/air-quality stress.
4. **Need for Multi-Signal Crowd-Flow Analysis:** Sub-capacity turbulence and opposing pedestrian flows require optical-flow and zone-aware metrics beyond bounding-box counts.
5. **Need for Explainable Temporal Risk Assessment:** Black-box classifiers lack component-level attribution, while unsmoothed single-frame thresholds suffer from detector-jitter false alarms and level flapping.
6. **Need for Integrated Incident and Responder Coordination:** Risk scores alone do not close the operational loop without multi-venue isolation, P1–P4 prioritization, and lightweight responder dispatch.

---

## 2. Established Problems vs. Claims Demonstrated by CrowdGuard AI

- **Demonstrated by CrowdGuard AI:** (a) Bounded priority-aging CPU scheduling across `1–6` streams (`0` timeouts, `0` starvation, `15.97 FPS` single-stream, `30.40 FPS` aggregate at `N=4`); (b) Zero-persistence RAM-only frame processing with aggregate-only SQLite persistence; (c) Mechanistic multi-signal ATZRI `7+1` fusion and EMA stability–responsiveness trade-offs; (d) Full-stack multi-venue RBAC and one-time-token Responder PWA dispatch.
- **Not Demonstrated (Open Problems):** Real-world stampede/emergency detection recall, dense-crowd counting accuracy (`ShanghaiTech`), standard `MOT17` tracking accuracy, and superior short-horizon forecasting (`PredictiveCongestionEngine` underperformed baselines).
