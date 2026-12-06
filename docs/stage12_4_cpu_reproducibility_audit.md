# Stage 12.4 — CPU Benchmark Reproducibility Audit

**Date:** 2026-12-06  
**Audited Script:** [run_stage11_4_cpu_benchmarks.py](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/run_stage11_4_cpu_benchmarks.py)  
**Audited Implementation:** [pipeline.py](file:///C:/Users/manoj/Desktop/HACKATHON/vision/pipeline.py), [scheduler.py](file:///C:/Users/manoj/Desktop/HACKATHON/vision/scheduler.py)

---

## 1. Experimental Control Checklist

| Control Parameter | Verification Result | Detail |
|---|---|---|
| Identical source video | **Verified** | `samples/demo_crowd.mp4` (`640x360`, `60` frames preloaded in RAM) |
| Identical model architecture & tracker | **Verified** | `PersonTracker` (`classes=[0]`, `tracker="bytetrack.yaml"`, default `conf`) |
| Identical warmup & measurement window | **Verified** | Model init before `barrier.wait()`, `1.0 s` warmup, `5.0 s` measurement |
| FPS & per-camera accounting | **Verified** | `total_inferences / elapsed`, per-camera counters summed & averaged |
| Latency scope nuance | **Verified (Noted)** | `dt_ms` measures in-slot `detect_and_track + motion + ATZRI` time (`p95`), **excluding** `acquire_slot()` queue wait time |
| Adaptive skips vs. unintended drops | **Verified** | `mark_adaptive_skipped()` tracked separately from `queue_overflow_drops` and `scheduler_timeouts` |
| Proper worker shutdown | **Verified** | `stop_event.set()`, `t.join(timeout=5.0)`, `threads_after <= threads_before` (`True` in `25/25` trials) |

---

## 2. Fairness of the `3.09x` PyTorch vs. ONNX Comparison

- **Valid for Production Defaults:** Both backends were invoked through the exact production `PersonTracker` class (`backend="pytorch"` vs. `backend="onnx"`), using `models/person-detector.pt` vs. `models/person-detector.onnx` with Ultralytics + ONNX Runtime `1.32.0` (`CPUExecutionProvider`). Under CrowdGuard AI's shipped defaults, PyTorch (`15.97 FPS`, `539.48 MB` RSS) is genuinely **`3.09x` faster** than ONNX Runtime (`5.16 FPS`, `1051.54 MB` RSS).
- **Qualification:** This does **not** prove PyTorch is universally faster than optimized ONNX Runtime; `PersonTracker` does not configure custom `onnxruntime.SessionOptions()` (`intra_op_num_threads`, graph optimization level, or INT8 quantization).

---

## 3. Six-Camera (`N=6`) Service-Quality Assessment

| Metric | `N=1` (PyTorch) | `N=4` (PyTorch) | `N=6` (PyTorch) |
|---|---:|---:|---:|
| Aggregate FPS | `15.97` | `30.40` | `30.72` |
| Per-Camera FPS | `15.97` | `7.60` | `5.12` |
| `p95` In-Slot Latency (ms) | `78.51` | `153.15` | `155.70` |
| System CPU% Mean | `60.66%` | `84.95%` | `100.00%` |
| Adaptive Skips (5 trials) | `0` | `1,062` | `1,546` |

**Audit Conclusion:** At `N=6`, the system is **CPU-saturated (`100%`)**. `AdaptiveCameraScheduler` prevents collapse (`0` timeouts, `0` starved cameras), **but** `5.12 FPS/camera` (`~195 ms` between processed frames) is acceptable only for coarse occupancy/ATZRI monitoring (~5 Hz), **not** high-frame-rate multi-target tracking. Aggregate throughput should not be cited without per-camera FPS.
