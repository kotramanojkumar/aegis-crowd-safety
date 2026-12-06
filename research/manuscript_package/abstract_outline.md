# Abstract & Introduction Outline (For PaperOrchestra Drafting)

## Abstract Outline (`<= 250` words target)
1. **Context & Problem:** Video crowd monitoring often relies on GPU-heavy models, persistent video storage, or biometric/Re-ID tracking, while raw occupancy thresholds miss sub-capacity counterflow, restricted-zone intrusion, and environmental stress.
2. **System Design:** Present CrowdGuard AI, a CPU-only, zero-persistence web platform combining YOLOv8n + camera-scoped ByteTrack, Farneback per-zone flow, an Adaptive Camera Scheduler (`max_concurrent=4` priority-aging), and ATZRI `7+1` temporal risk scoring.
3. **Experimental Scope:** Report `COCO128` detection (`126` images, `AP50=0.6360`), `n=5` multi-stream CPU benchmarks (`15.97 FPS` at `N=1`, `30.40 FPS` aggregate at `N=4`, `3.09x` PyTorch vs. default ONNX), `10`-scenario mechanistic ATZRI ablation (`6/6` hazards, `31 -> 0` stale-weather FP), EMA stability simulation (`~55%` noise SD cut), and benign-video specificity (`9/9 = 1.0000`).
4. **Honest Scope:** Note that `MOT17` tracking accuracy and real-world hazardous crowd recall remain unvalidated, and heuristic trend forecasting is excluded from defended claims.

## Introduction Outline
1. **Motivation:** Privacy risks + CPU deployment constraints + multi-signal crowd dynamics.
2. **Gap in Existing Systems:** Heavy GPU density counters (CSRNet/DM-Count) vs. privacy-invasive Re-ID vs. raw headcount thresholds.
3. **Contributions:** (a) Priority-aging CPU scheduler (`RQ1`); (b) ATZRI `7+1` non-diluting fusion & staleness attenuation (`RQ2`); (c) RAM-only zero-persistence privacy architecture (`RQ3`); (d) Quantified EMA stability–lag trade-off (`RQ4`).
