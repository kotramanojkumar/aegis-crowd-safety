# Stage 13.5 — CPU Benchmark Evidence Freeze

**Date:** 2026-12-06  
**Frozen Raw Artifacts:** [stage11_4_cpu_benchmarks.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_4_cpu_benchmarks.json) | [stage11_4_cpu_benchmarks_trials.csv](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_4_cpu_benchmarks_trials.csv) | [stage11_4_cpu_benchmarks_summary.csv](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_4_cpu_benchmarks_summary.csv)

---

## 1. Frozen Benchmark Baseline (`Intel Core i7-1360P`, CPU-only, `5` trials/config)

- **Fixed Protocol:** `samples/demo_crowd.mp4` (`640x360`, `60` frames preloaded in RAM), `1.0 s` warmup, `5.0 s` measurement window, `AdaptiveCameraScheduler(max_concurrent=4)`.

| Config | Mean Agg FPS ± SD | 95% $t$-CI ($df=4$) | Mean Per-Cam FPS | `p50` / `p95` / `p99` (ms) | Mean CPU% | Peak RSS (MB) | Timeouts / Drops / Starved | Cleanup OK |
|---|---:|---|---:|---:|---:|---:|---|---|
| `pytorch_n1` | `15.97 ± 1.76` | `[13.78, 18.15]` | `15.97` | `61.11 / 78.51 / 102.36` | `60.66%` | `539.48` | `0 / 0 / 0` | `5/5` |
| `pytorch_n2` | `21.40 ± 2.35` | `[18.48, 24.33]` | `10.70` | `92.73 / 107.09 / 119.53` | `64.11%` | `735.18` | `0 / 0 / 0` | `5/5` |
| `pytorch_n4` | `30.40 ± 3.27` | `[26.34, 34.46]` | `7.60` | `129.96 / 153.15 / 186.92` | `84.95%` | `941.64` | `0 / 0 / 0` | `5/5` |
| `pytorch_n6` | `30.72 ± 2.38` | `[27.76, 33.68]` | `5.12` | `127.92 / 155.70 / 172.93` | `100.00%` | `1108.86` | `0 / 0 / 0` | `5/5` |
| `onnx_n1` | `5.16 ± 0.25` | `[4.86, 5.47]` | `5.16` | `184.45 / 224.73 / 240.33` | `57.55%` | `1051.54` | `0 / 0 / 0` | `5/5` |

---

## 2. Frozen Scope Qualifications

1. **`N=6` Saturation:** `N=6` operates at `100.0%` CPU with `5.12 FPS/camera` (`1,546` adaptive frame skips over `5` trials), suitable only for coarse occupancy/risk sampling, not smooth multi-target tracking.
2. **`3.09x` PyTorch Advantage:** Verified via Welch's $t$-test ($t=13.605, p<0.001$) **strictly for the shipped default runtime configurations** (`PersonTracker` PyTorch vs. default Ultralytics ONNX `CPUExecutionProvider`), not custom-tuned ONNX Runtime or GPU/other CPUs.
