# Stage 14.5.4 — Research Novelty and Claim Audit

**Date:** 2026-12-06

---

## 1. Contribution Framing Assessment

The primary contribution (*"CrowdGuard AI: Design and Experimental Evaluation of a CPU-Efficient Privacy-Preserving Crowd Monitoring System with ATZRI-Based Risk Assessment"*) is accurately framed as an **applied systems and architecture contribution**, not an algorithmic deep-learning breakthrough.

| Category | Audited Items |
|---|---|
| **Demonstrated Engineering Contributions** | Full-stack FastAPI + React 19 + SQLite WAL (`42` tables), `9`-role multi-venue RBAC, P1–P4 alerting, playbooks, one-time-token Responder PWA (`116/116` pytest, `5/5` Vitest). |
| **Experimentally Supported Findings** | `AdaptiveCameraScheduler` (`max_concurrent=4`, `0` starvation/timeouts/drops across `25` CPU trials, `30.40 FPS` at `N=4`); `COCO128` (`126` images, `AP50=0.6360`); `3.09x` PyTorch vs. default ONNX on `i7-1360P`; EMA simulation (`~55%` noise SD cut vs. `+1/+5` step delay). |
| **Mechanistically Supported Findings** | ATZRI `7+1` synthetic ablation (`6/6` hazards vs. `5/6` `A/B`, `S9` stale FP `31 -> 0`). |
| **Architectural Claims** | Zero-persistence RAM-only `FrameRingBuffer`, camera-scoped ByteTrack, aggregate-only `OccupancySnapshot`. |
| **Unvalidated Hypotheses** | Real-world crowd-hazard/emergency recall (`0` hazard clips); `MOT17` tracking accuracy (`NOT EVALUATED`); dense-crowd counting (`ShanghaiTech`/`CrowdHuman`). |
| **Unsupported Claims (Excluded)** | `PredictiveCongestionEngine` forecasting superiority (underperformed `Persistence` & `10-Step Linear Trend` baselines). |

## 2. Check for Overstatements

- YOLOv8n, ByteTrack, Farneback optical flow, EMA, and RBAC are explicitly acknowledged as **standard primitives**, not novel algorithms.
- `PredictiveCongestionEngine` is explicitly excluded from defended contributions.

**Verdict:** **`PASS`**
