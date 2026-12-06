# Stage 14.3 — Research Questions and Hypotheses

**Date:** 2026-12-06

---

## RQ1 — Bounded Multi-Camera CPU Scheduling
- **Motivation:** Commodity CPU hosts saturate rapidly under concurrent YOLO + optical-flow inference.
- **$H_0$:** An adaptive concurrency-bounded scheduler cannot prevent camera starvation, queue drops, or thread leaks when scaling beyond `1` stream up to `N=6` on CPU.
- **$H_1$:** `AdaptiveCameraScheduler` (`max_concurrent=4`, priority-aware FIFO + `100 ms/level` aging, adaptive stride `1/2/3`) maintains `0` starved cameras, `0` timeouts, `0` queue drops, and `100%` worker cleanup across `N=1..6` streams.
- **Variables:** IV = stream count (`N=1,2,4,6`), backend (`PyTorch`, `ONNX`); DV = aggregate/per-camera FPS, `p50/p95/p99` latency, CPU%, RSS, timeouts, drops, starved cameras, cleanup.
- **Protocol & Metrics:** Stage 11.4 (`5` trials/config, `1.0 s` warmup, `5.0 s` window, RAM-preloaded `demo_crowd.mp4`).
- **Existing Evidence:** **`EXPERIMENTALLY SUPPORTED`** (`0` timeouts/drops/starved across `25` trials; `30.40 FPS` at `N=4`, saturating at `30.72 FPS` / `5.12 FPS/cam` at `N=6`).
- **Limitations:** Tested on homogeneous looped `640x360` video on one laptop CPU (`i7-1360P`), not live RTSP network jitter.

## RQ2 — ATZRI 7+1 Multi-Signal vs. Occupancy-Only Behavior
- **Motivation:** Raw occupancy misses counterflow, restricted intrusion, and environmental stress.
- **$H_0$:** ATZRI `7+1` exhibits identical hazard detection and false-HIGH behavior to occupancy-only scoring across multi-signal stress scenarios.
- **$H_1$:** ATZRI `7+1` detects non-occupancy hazards (restricted intrusion, severe weather) while `0.5x` staleness attenuation suppresses stale-weather false alarms.
- **Variables:** IV = ATZRI ablation configuration (`A`–`G`); DV = scenario detection (`k/6`), false HIGH rate, level flips, detection delay.
- **Protocol & Metrics:** Stage 11.2 (`10` synthetic scenarios, `40` steps each) + Stage 11.3 (`9` benign `1.0 s` real/test windows).
- **Existing Evidence:** **`MECHANISTICALLY SUPPORTED`** (`6/6` synthetic scenarios vs `5/6` for `A/B`; `S9` stale FP `31 -> 0`; benign video specificity `9/9 = 1.0000`).
- **Limitations:** Stage 11.2 labels are algorithm-coupled (Stage 12.2); Stage 11.3 has `0` real hazardous crowd clips (`sensitivity = NOT EVALUATED`).

## RQ3 — Zero-Persistence RAM-Only Privacy Architecture
- **Motivation:** Video crowd analytics must avoid biometric surveillance and persistent media exposure.
- **$H_0$:** Live multi-camera tracking and MJPEG streaming require persistent disk frame/video writes or biometric embeddings.
- **$H_1$:** Camera-scoped ByteTrack + `FrameRingBuffer` (`maxlen=60/90`) + aggregate `OccupancySnapshot` persistence operate with zero biometric libs and zero runtime disk media writes.
- **Variables:** IV = pipeline execution (`CameraStreamWorker`, `MobileIngestWorker`, `ATZRIEngine`); DV = disk media writes in `data/`, biometric imports, DB schema tables.
- **Protocol & Metrics:** Stage 11.7 & 12.6 static code audit + runtime `data/` filesystem scan + `test_phase6_security.py`.
- **Existing Evidence:** **`EXPERIMENTALLY SUPPORTED` (architectural/runtime)** (`0` biometric libs, `0` Stage 11–13 disk media writes).
- **Limitations:** Legacy `2026-12-02` media files exist in `data/media/`; no external GDPR/DPDP legal audit or formal re-ID attack evaluation.

## RQ4 — Temporal Smoothing vs. Alert Responsiveness Trade-Off
- **Motivation:** Unsmoothed risk scores flap near thresholds, while excessive smoothing delays alerts.
- **$H_0$:** Temporal EMA (`alpha=0.35`) + `3`-pt hysteresis reduces boundary noise without introducing measurable alert delay.
- **$H_1$:** Production `alpha=0.35` + hysteresis reduces boundary noise SD and level flips at the cost of measurable multi-step transition delay.
- **Variables:** IV = `ema_alpha in {0.20, 0.35, 0.50, 0.70, 1.00}` and hysteresis toggle; DV = noise SD ratio, boundary flips, step/ramp/recovery delays.
- **Protocol & Metrics:** Stage 12.5 isolated simulation (`20->80` step, `+3/step` ramp, `80->20` recovery, `48.0 ± 3.5` boundary noise).
- **Existing Evidence:** **`EXPERIMENTALLY SUPPORTED` (simulation)** (`55%` noise SD reduction, flips `25 -> 1`, `+1` step to `HIGH`, `+5` steps to `CRITICAL`; Stage 11.2 `7.33`-step mean lag).
- **Limitations:** Simulation uses synthetic step/ramp/Gaussian profiles; optimal `alpha` depends on camera frame rate.
