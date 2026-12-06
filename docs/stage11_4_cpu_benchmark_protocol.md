# Stage 11.4 — Controlled Multi-Stream CPU Benchmark Protocol

**Date:** 2026-12-06  
**Script:** [run_stage11_4_cpu_benchmarks.py](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/run_stage11_4_cpu_benchmarks.py)  
**Scheduler:** `vision.scheduler.AdaptiveCameraScheduler(max_concurrent=4)`

---

## 1. Benchmark Design

To evaluate CPU efficiency, multi-stream scaling, latency tail behavior, and scheduler fairness under reproducible conditions:

- **Input Source:** `samples/demo_crowd.mp4` (`640x360`, `60` frames) preloaded into RAM (`0` disk I/O during measurement, `0` frame persistence).
- **Pipeline Per Inference:** `PersonTracker` (YOLOv8n + ByteTrack) $\rightarrow$ `PerZoneMotionAnalyzer` (Farneback optical flow) $\rightarrow$ `ATZRIEngine.assess_zone()`.
- **Configurations Tested:**
  - `pytorch_n1` (`1` worker thread, PyTorch CPU)
  - `pytorch_n2` (`2` concurrent worker threads, PyTorch CPU)
  - `pytorch_n4` (`4` concurrent worker threads, PyTorch CPU)
  - `pytorch_n6` (`6` concurrent worker threads, PyTorch CPU — oversubscribed beyond `max_concurrent=4`)
  - `onnx_n1` (`1` worker thread, ONNX Runtime `CPUExecutionProvider`)
- **Trials & Timing:** `5` independent trials per configuration (`25` total trials). Each trial runs:
  1. Model initialization prior to synchronization barrier.
  2. `1.0 s` warmup window.
  3. `5.0 s` measurement window (`0.25 s` `psutil` CPU% & RSS sampling).
  4. Thread join & cleanup verification (`threads_after <= threads_before`).

---

## 2. Recorded Metrics

- **Throughput:** Aggregate FPS (`total_inferences / elapsed_s`), Per-camera FPS (`mean`, `min`, `max`).
- **Latency:** `p50`, `p95`, and `p99` end-to-end per-inference latency (`ms`).
- **Resource Usage:** Mean/max system CPU% and peak process RSS (`MB`).
- **Scheduler Health:** `adaptive_skipped_frames`, `queue_overflow_drops`, `scheduler_timeouts`, `peak_concurrent`, `starved_cameras` (`0` inferences in measurement window), and `worker_cleanup_ok`.
