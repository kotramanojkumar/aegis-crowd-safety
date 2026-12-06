# CrowdGuard AI: Design and Experimental Evaluation of a CPU-Efficient Privacy-Preserving Crowd Monitoring System with ATZRI-Based Risk Assessment

**Authors:** `[Author 1 Placeholder]`, `[Author 2 Placeholder]`, `[Author 3 Placeholder]*`  
**Affiliation:** `[Department / School Placeholder, Institution Placeholder, City, Country]`  
**Corresponding Author:** `[corresponding.author@institution.edu]`  
**Target Journal:** Springer *Multimedia Tools and Applications* (MTAP)

---

## Abstract
See [abstract.md](file:///C:/Users/manoj/Desktop/HACKATHON/research/manuscript_draft/stage15/abstract.md).

## 1. Introduction
Addresses GPU-cost and privacy barriers in video crowd monitoring and the blindness of occupancy-only thresholds to counterflow, restricted intrusion, and environmental stress. Introduces CrowdGuard AI as an applied systems architecture uniting bounded CPU scheduling, zero-persistence RAM-only processing, and ATZRI `7+1` temporal risk scoring.

## 2. Related Work
Synthesizes dense crowd counting (CSRNet [3], DM-Count [4], CrowdHuman [2]), appearance-free tracking (ByteTrack [5]), optical-flow crowd anomaly analysis (Farnebäck [1], Chakole et al. [7]), and privacy-preserving edge architectures (Stanciu et al. [6], Brazauskas et al. [8]).

## 3. Research Problem and Contributions
Defines `RQ1`–`RQ4` and four verified contributions: (1) `AdaptiveCameraScheduler` (`EXPERIMENTALLY SUPPORTED`), (2) ATZRI `7+1` (`MECHANISTICALLY SUPPORTED`), (3) RAM-only zero-persistence privacy (`ARCHITECTURALLY VERIFIED`), and (4) Full-stack RBAC/PWA dispatch (`VERIFIED IMPLEMENTATION`).

## 4. System Architecture
Documents FastAPI backend, React 19 UI, `CameraStreamWorker`/`MobileIngestWorker` (`FrameRingBuffer` cleared on `stop()`), `PersonTracker` (YOLOv8n + camera-scoped ByteTrack), `CrowdAnalyticsEngine`, `PerZoneMotionAnalyzer` (Farneback width `240`), `AdaptiveCameraScheduler` (`max_concurrent=4`), and P1–P4 Responder PWA dispatch.

## 5. ATZRI Mathematical Formulation
Exact equations from `vision/atzri.py` (post-Stage 13.1 `max(0.0, ...)` clamping on `O, D`), `normal`-zone `75.0` ceiling, Rothfusz Heat Index, `0.7*max + 0.3*mean` environmental compounding, `0.5x` staleness attenuation, EMA (`alpha=0.35`), and `3`-pt hysteresis.

## 6. Experimental Methodology
Separates `COCO128` (`126` paired images), `MOT17` (`NOT EVALUATED`), `10`-scenario synthetic ATZRI ablation, `9`-window benign video validation (`1` annotator), `5`-trial CPU benchmarks (`i7-1360P`), and isolated EMA simulations.

## 7. Experimental Results
- `COCO128`: `AP50=0.6360`, `mAP50-95=0.4772`, `Precision=0.8019`, `Recall=0.6535`, `F1=0.7202`, `MAE=0.5952`, `13.15 FPS`.
- CPU Scaling: `15.97 ± 1.76 FPS` (`N=1`), `21.40 ± 2.35 FPS` (`N=2`), `30.40 ± 3.27 FPS` (`N=4`), `30.72 ± 2.38 FPS` (`N=6`, `5.12 FPS/cam`, `100%` CPU); `onnx_n1 = 5.16 ± 0.25 FPS` (`3.09x` PyTorch default speedup, Welch `t=13.605`); `0` timeouts/drops/starvation.
- ATZRI Ablation: Config `G` detects `6/6` synthetic hazards (`31 -> 0` stale-weather FP) at `7.33`-step lag. Benign video specificity `= 1.0000` (`9/9`).
- EMA (`alpha=0.35` + hysteresis): `~55%` noise SD cut (`0.450x`), flips `25 -> 1`, `+1`/`+5` step lag (`20 -> 80`).

## 8. Discussion
Interprets CPU saturation beyond `N=4`, synthetic vs. field validation boundaries, EMA stability–lag trade-offs (without claiming optimality), and explicit exclusion of `PredictiveCongestionEngine` (`UNSUPPORTED`).

## 9. Privacy, Ethics and Data Governance
Confirms zero biometrics/face recognition, RAM-only ring buffers, aggregate-only `OccupancySnapshot` persistence, `116/116` pytest + `5/5` Vitest passing, and distinguishes architectural guarantees from external legal/security certification.

## 10. Limitations and Threats to Validity
Preserves all `8` required limitations (`MOT17`, dense benchmarks, hazardous video, single annotator, synthetic coupling, single CPU, PostgreSQL, external audit, predictive AI exclusion).

## 11. Conclusion and Future Work
Summarizes verified systems/mechanistic contributions and future empirical validation roadmap.

## Declarations & References
Uses explicit placeholders and the `8` verified references in [references.bib](file:///C:/Users/manoj/Desktop/HACKATHON/research/manuscript_draft/stage15/references.bib).
