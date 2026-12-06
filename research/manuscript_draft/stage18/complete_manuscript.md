# CrowdGuard AI: Design and Experimental Evaluation of a CPU-Efficient Privacy-Preserving Crowd Monitoring System with ATZRI-Based Risk Assessment

**Authors:** `[Author 1 Placeholder]*`, `[Author 2 Placeholder]`, `[Author 3 Placeholder]`  
**Affiliation:** `[Department / School Placeholder, Institution Placeholder, City, Country]`  
**Corresponding Author:** `[corresponding.author@institution.edu]`  
**Target Journal:** Springer Nature — *Multimedia Tools and Applications* (`sn-jnl`, `sn-mathphys-num`)

---

## Abstract
See [abstract.md](file:///C:/Users/manoj/Desktop/HACKATHON/research/manuscript_draft/stage17/abstract.md) (`216` words).

## 1. Introduction
Addresses three coupled deployment barriers: (1) hardware cost of GPU-dependent density-map networks, (2) privacy exposure from persistent video/biometric surveillance, and (3) oversimplification of headcount-only risk thresholds. Introduces **CrowdGuard AI**, combining commodity CPU scheduling (`AdaptiveCameraScheduler`), RAM-only zero-persistence processing, and the explainable **ATZRI 7+1** temporal risk engine.

## 2. Related Work
Critically synthesizes dense crowd counting (CSRNet [3], DM-Count [4], CrowdHuman [2]), appearance-free tracking (ByteTrack [5]), optical-flow crowd anomaly analysis (Farnebäck [1], Chakole et al. [7]), and privacy-preserving edge architectures (Stanciu et al. [6], Brazauskas et al. [8]).

## 3. Research Problem and Contributions
Defines `RQ1`–`RQ4` and cleanly separates verified contributions: (1) `AdaptiveCameraScheduler` (`Experimentally Supported`), (2) ATZRI `7+1` (`Mechanistically Supported`), (3) RAM-only zero-persistence privacy (`Architecturally Verified`), and (4) Full-stack RBAC/Responder PWA (`Verified Implementation`).

## 4. System Architecture
Details six camera ingestion modes, `FrameRingBuffer` (`maxlen=90/60`, cleared on `stop()`), `PersonTracker` (YOLOv8n `classes=[0]` + camera-scoped `bytetrack.yaml`), `CrowdAnalyticsEngine` (polygon zones + tripwires), `PerZoneMotionAnalyzer` (Farneback width `240` px), `AdaptiveCameraScheduler` (`max_concurrent=4`, priority-aware FIFO + `100 ms/level` aging, stride `1/2/3`), aggregate `OccupancySnapshot` persistence, and P1–P4 Responder PWA dispatch.

## 5. ATZRI Mathematical Formulation
Reproduces `vision/atzri.py` verbatim: `7` normalized camera factors (`O, D, M, F, Z, E, P`) with Stage 13 `max(0.0, ...)` clamping, `normal`-zone `75.0` ceiling, exact **9-term Rothfusz Heat Index polynomial**, non-double-counted environmental compounding (`0.7*max + 0.3*mean`), `0.5x` staleness attenuation, EMA (`alpha=0.35`), and `3`-pt hysteresis (`22/25, 47/50, 72/75`).

## 6. Experimental Methodology
Separates six protocols on `Intel Core i7-1360P` (`seed=42`): (1) `COCO128` (`126` paired images, `254` GT boxes); (2) `MOT17` feasibility (`NOT EVALUATED`, `5.86 GB` monolithic ZIP); (3) CPU scaling (`5` trials/cfg, `1.0 s` warmup, `5.0 s` window); (4) ATZRI `7`-config mechanistic ablation (`10` synthetic scenarios, `400` steps/cfg); (5) `9`-window benign video (`1` annotator); and (6) EMA simulation + privacy/regression audits.

## 7. Experimental Results
- **COCO128 (Table 1):** `Precision=0.8019`, `Recall=0.6535`, `F1=0.7202`, `AP50=0.6360`, `mAP50-95=0.4772`, `MAE=0.5952`, `13.15` inf-only FPS.
- **CPU Benchmarks (Table 2, Figs. 1–2):** `pytorch_n1=15.97±1.76`, `n2=21.40±2.35`, `n4=30.40±3.27`, `n6=30.72±2.38` (`5.12 FPS/cam`, `100%` CPU), `onnx_n1=5.16±0.25` (`3.09x` PyTorch default speedup, Welch `t=13.605`); `0` timeouts/drops/starvation, `25/25` cleanup.
- **ATZRI Ablation (Table 3, Fig. 3):** Config `G` detects `6/6` hazards (`31 -> 0` stale-weather FP, `precision=0.9899`, `F1=0.8133`, `7.33`-step lag).
- **EMA & Privacy (Tables 4–5, Fig. 4):** `alpha=0.35` + hysteresis cuts noise SD `~55%` (`0.450x`) and flips `25 -> 1` at `+1`/`+5` step lag; benign specificity `1.0000` (`9/9`); `116/116` pytest + `5/5` Vitest passed.

## 8. Discussion
Interprets `N=4` vs. `N=6` service degradation (`5.12 FPS/cam`), shipped-default ONNX scope, ATZRI `wZ+wE` trade-off, EMA stability–lag trade-off (not claimed optimal), and explicit exclusion of `PredictiveCongestionEngine` (`Unsupported`, Table 6).

## 9. Privacy, Ethics and Data Governance
Documents application-level RAM-only controls, aggregate-only DB persistence, legacy file separation, and absence of external legal/security certification.

## 10. Limitations and Threats to Validity
Preserves all `8` required limitations without softening negative findings.

## 11. Conclusion and Future Work
Summarizes verified applied-systems contributions and empirical validation roadmap (`MOT17`, hazardous crowd video, multi-annotator $\kappa$, PostgreSQL, external security audit).

## Backmatter & Declarations
Includes explicit placeholders for Acknowledgments, Funding, Competing Interests, Ethics Approval, Consent, Data Availability, and Author Contributions, plus the `8` verified references.
