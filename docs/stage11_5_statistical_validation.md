# Stage 11.5 — Statistical Validation & Methodological Constraints

**Date:** 2026-12-06  
**Raw Stats Artifact:** [stage11_5_stats.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_5_stats.json)

---

## 1. Experimental Units and Dependence Structure

| Experiment | Experimental Unit | Sample Size | Independence Status | Valid Statistical Treatment |
|---|---|---|---|---|
| **Stage 11.2 (ATZRI Ablation)** | `1` time step (`t=0..39`) within `10` deterministic scenarios | `400` steps/config (`10` scenarios) | **Autocorrelated repeated measures** (EMA + persistence window `W=15` depend on prior steps) | Report exact confusion-matrix counts (`TP/FP/TN/FN`), step-level rates, scenario-level detection (`k/6`), and score distributions descriptively; **do NOT treat `400` steps as 400 i.i.d. observations** for $p$-values. |
| **Stage 11.3 (Human-Labelled Video)** | `1.0 s` non-overlapping window | `9` windows across `2` unique videos (`135` frames) | **Temporally correlated** within each video; single annotator | Report exact `TN/FP` counts and specificity (`9/9 = 1.0000`) descriptively; **Cohen's $\kappa$ not applicable** (single annotator); sensitivity/F1 **`NOT EVALUATED`** (`0` positive windows). |
| **Stage 11.4 (CPU Benchmarks)** | `1` independent `5.0 s` multi-thread trial | `5` trials per config (`25` total trials) | **Independent trials** (isolated warmup, measurement window, and worker teardown) | Mean, SD, median, IQR, and two-sided **95% Student-$t$ confidence intervals** ($df = 4$, $t_{0.975,4} = 2.776$). |

---

## 2. Stage 11.4 Parametric & Non-Parametric Summaries (`n = 5` trials/config)

### 2.1 Aggregate Throughput (`FPS`)

| Config | Mean | SD | Median | IQR | 95% $t$-CI |
|---|---:|---:|---:|---:|---|
| `pytorch_n1` | `15.967` | `1.758` | `15.529` | `2.185` | `[13.784, 18.149]` |
| `pytorch_n2` | `21.404` | `2.354` | `20.693` | `3.988` | `[18.482, 24.327]` |
| `pytorch_n4` | `30.400` | `3.267` | `31.011` | `4.838` | `[26.344, 34.456]` |
| `pytorch_n6` | `30.718` | `2.384` | `30.994` | `4.224` | `[27.758, 33.677]` |
| `onnx_n1` | `5.164` | `0.249` | `5.209` | `0.135` | `[4.855, 5.474]` |

### 2.2 Per-Camera Throughput (`FPS`) and `p95` Latency (`ms`)

| Config | Per-Cam FPS Mean ± SD | Per-Cam 95% $t$-CI | `p95` Latency Mean ± SD (`ms`) | `p95` 95% $t$-CI (`ms`) |
|---|---:|---|---:|---|
| `pytorch_n1` | `15.967 ± 1.758` | `[13.784, 18.149]` | `78.51 ± 11.31` | `[64.48, 92.55]` |
| `pytorch_n2` | `10.702 ± 1.177` | `[9.241, 12.164]` | `107.09 ± 15.73` | `[87.56, 126.62]` |
| `pytorch_n4` | `7.600 ± 0.817` | `[6.586, 8.614]` | `153.15 ± 21.79` | `[126.10, 180.21]` |
| `pytorch_n6` | `5.120 ± 0.397` | `[4.627, 5.613]` | `155.70 ± 14.85` | `[137.27, 174.13]` |
| `onnx_n1` | `5.164 ± 0.249` | `[4.855, 5.474]` | `224.73 ± 30.06` | `[187.41, 262.04]` |

---

## 3. Key Statistical Observations

1. **Non-Overlapping Confidence Intervals (`pytorch_n1` vs `onnx_n1`):** Single-stream PyTorch (`[13.784, 18.149]` FPS) and ONNX Runtime (`[4.855, 5.474]` FPS) have completely disjoint 95% confidence intervals, confirming a statistically robust `3.09x` throughput advantage for PyTorch on this CPU.
2. **Saturation Plateau (`pytorch_n4` vs `pytorch_n6`):** Aggregate FPS CIs at `N=4` (`[26.344, 34.456]`) and `N=6` (`[27.758, 33.677]`) overlap almost completely, confirming CPU saturation at `4` concurrent inferences (`~30–31 FPS` ceiling).
3. **Methodological Limitations:** Small `n=5` trial count yields wider $t$-intervals; Stage 11.2 relies on synthetic deterministic scenarios; Stage 11.3 has `0` positive hazard windows and `1` annotator.
