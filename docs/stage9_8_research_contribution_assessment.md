# Stage 9.8 — Research Contribution Assessment

| Component | Technically New vs Engineering Integration | Experimentally Supported? | Remains Hypothesis / Further Evidence Needed |
| :--- | :--- | :--- | :--- |
| **1. ATZRI 7+1 Formulation** | **Novel heuristic composition** (7 normalized camera signals + additive non-double-counted env stress + 3-pt hysteresis) | **Partially** (synthetic ablations + low-density video `0` FP) | Real-incident sensitivity/specificity against labelled crowd emergencies |
| **2. Motion + Occ + Env Fusion** | **Engineering + domain integration** (Rothfusz Heat Index + AQI + WMO + 0.5× stale attenuation) | **Yes (functional)** | Field calibration across hot/polluted outdoor events |
| **3. Privacy-Preserving Tracking** | **Engineering architecture** (60-frame RAM ring buffer, zero disk media, camera-scoped ByteTrack) | **Yes** (static + runtime FS + DB audits) | Formal adversarial/network audit |
| **4. Adaptive Inference Scheduler** | **Engineering contribution** (priority-aware FIFO + 100ms/level aging + separated skips/drops) | **Yes** (concurrency, anti-starvation, 3-min/level sustained) | Multi-node / GPU cluster scaling |
| **5. Short-Horizon Forecasting** | **Existing heuristic** (`PredictiveCongestionEngine`) | **Refuted vs baselines** (inferior to 10-step linear trend & persistence) | Replace/simplify with linear trend + calibrated quantile/conformal intervals |
| **6. Monitoring-to-Dispatch Loop** | **End-to-end engineering integration** (alerts -> P1–P4 -> playbooks -> Responder PWA/tokens) | **Yes (software/API)** | Live field responder pilot & Web Push delivery |
