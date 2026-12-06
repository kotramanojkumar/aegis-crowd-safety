# Stage 11.4 — Controlled Multi-Stream CPU Benchmark Results

**Date:** 2026-12-06  
**Protocol:** [stage11_4_cpu_benchmark_protocol.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_4_cpu_benchmark_protocol.md)  
**Raw Data:** [stage11_4_cpu_benchmarks.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_4_cpu_benchmarks.json) | [stage11_4_cpu_benchmarks_summary.csv](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_4_cpu_benchmarks_summary.csv)  
**Figures:** [stage11_4_cpu_scaling_fps.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/stage11_4_cpu_scaling_fps.png) | [stage11_4_cpu_latency_tail.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/stage11_4_cpu_latency_tail.png)

---

## 1. Five-Trial Summary Table (`5` trials × `5.0 s` measurement window per config)

| Config | Streams | Agg FPS (Mean ± SD) | Per-Cam FPS (Mean ± SD) | p50 (ms) | p95 (ms) | p99 (ms) | CPU% Mean | Peak RSS (MB) | Adaptive Skips (5-trial sum) | Queue Drops | Timeouts | Peak Conc. | Starved Cams | Cleanup OK |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| `pytorch_n1` | `1` | `15.97 ± 1.76` | `15.97 ± 1.76` | `61.11` | `78.51` | `102.36` | `60.66%` | `539.48` | `0` | `0` | `0` | `1` | `0` | `True` |
| `pytorch_n2` | `2` | `21.40 ± 2.35` | `10.70 ± 1.18` | `92.73` | `107.09` | `119.53` | `64.11%` | `735.18` | `80` | `0` | `0` | `2` | `0` | `True` |
| `pytorch_n4` | `4` | `30.40 ± 3.27` | `7.60 ± 0.82` | `129.96` | `153.15` | `186.92` | `84.95%` | `941.64` | `1062` | `0` | `0` | `4` | `0` | `True` |
| `pytorch_n6` | `6` | `30.72 ± 2.38` | `5.12 ± 0.40` | `127.92` | `155.70` | `172.93` | `100.00%` | `1108.86` | `1546` | `0` | `0` | `4` | `0` | `True` |
| `onnx_n1` | `1` | `5.16 ± 0.25` | `5.16 ± 0.25` | `184.45` | `224.73` | `240.33` | `57.55%` | `1051.54` | `132` | `0` | `0` | `1` | `0` | `True` |

---

## 2. Key Scaling & Scheduler Findings

1. **Multi-Stream Throughput Scaling & Saturation:**
   - Aggregate CPU throughput scaled from **`15.97 FPS`** (`N=1`) to **`21.40 FPS`** (`N=2`, `1.34x`) and **`30.40 FPS`** (`N=4`, `1.90x`), saturating at **`30.72 FPS`** (`N=6`) as system CPU reached **`100.0%`**.
2. **Bounded Concurrency & Zero Starvation:**
   - `AdaptiveCameraScheduler(max_concurrent=4)` strictly capped `peak_concurrent = 4` even under `N=6` oversubscription, with **`0` starved cameras**, **`0` scheduler timeouts**, **`0` queue overflow drops**, and **`100%` clean worker thread teardown** across all `25` trials.
   - Under `N=4` and `N=6`, adaptive stride shedding (`1,062` and `1,546` skipped frames over 5 trials) kept per-camera inference latency bounded (`p95 = 153.15 ms` at `N=4`, `155.70 ms` at `N=6`).
3. **PyTorch vs. ONNX Runtime on CPU:**
   - Single-stream PyTorch (`15.97 FPS`, `p95 = 78.51 ms`, `539.48 MB` peak RSS) outperformed ONNX Runtime `CPUExecutionProvider` (`5.16 FPS`, `p95 = 224.73 ms`, `1051.54 MB` peak RSS) by **`3.09x` in throughput** on this Intel Core i7-1360P Windows CPU environment.
