# CrowdGuard AI — Stage 11 Final Experimental Validation Report

**Project:** CrowdGuard AI (`AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System`)  
**Date:** 2026-12-06  
**Environment:** Windows 11 (`Intel Core i7-1360P`, `12` physical / `16` logical cores, `15.65 GB` RAM, CPU-only PyTorch `2.14.1+cpu`, ONNX Runtime `1.32.0`, OpenCV `4.14.0`)  
**Baseline Commit:** `main` @ `e7aa2b415284da7b9fbb74cbdb7602d450165f27`

---

## 1. Executive Verdict Table (8 Dimensions)

| # | Evaluation Dimension | Stage 11 Verdict | Key Measured Evidence |
|---|---|---|---|
| 1 | **Reproducibility & Protocol Rigor** | **`STRONG`** | SHA-256 checksums, hardware/SW versions, deterministic `seed=42`, duplicate sample detection (`demo_crowd.mp4 == demo.mp4`), and strict production-code isolation (`experiments/stage11/`). |
| 2 | **Standard Tracking Benchmark (MOT17)** | **`INSUFFICIENT`** (`NOT EVALUATED`) | `MOT17.zip` is `5.86 GB` (`5,860,214,001` bytes); individual sequence ZIPs return `HTTP 404`; `motmetrics`/`scipy` not installed. MOTA/IDF1/HOTA remain unmeasured. |
| 3 | **ATZRI Multi-Signal Ablation (Controlled)** | **`MODERATE`** | Complete ATZRI (**Config G**) detects `6/6` synthetic hazard scenarios (vs. `5/6` for A/B/C/E, `4/6` for D), drops `S9` stale-weather FP from `31` (Config F) to `0`, and cuts false HIGH rate to `0.0039` (`precision = 0.9899`, `F1 = 0.8133`), at a measured `7.33`-step EMA lag. |
| 4 | **Human-Labelled Crowd-Risk Video Validation** | **`PARTIAL`** | `9/9` (`1.0000` specificity, `0` false alerts) on `2` unique benign local videos (`demo_crowd.mp4`, `crossing_test.mp4`). Sensitivity/F1 **`NOT EVALUATED`** (`0` positive hazard windows) and Cohen's $\kappa$ **`NOT APPLICABLE`** (`1` annotator). |
| 5 | **CPU Efficiency & Multi-Stream Scaling** | **`STRONG`** | 5-trial benchmarks show `15.97 ± 1.76 FPS` (`N=1` PyTorch, `p95=78.51 ms`), scaling to `30.40 ± 3.27 FPS` (`N=4`) and saturating at `30.72 ± 2.38 FPS` (`N=6`), with `0` starved cameras, `0` timeouts, `0` queue drops, and `100%` cleanup. PyTorch beats ONNX (`5.16 FPS`) by `3.09x`. |
| 6 | **Statistical Rigor & Honesty** | **`STRONG`** | Explicitly separates i.i.d. 5-trial CPU runs (95% $t$-CIs, $df=4$) from autocorrelated time-series steps (Stage 11.2/11.3), and avoids invalid $p$-values or fabricated metrics. |
| 7 | **Privacy-Preserving Architecture** | **`STRONG`** | Zero-persistence RAM ring buffer (`0` new media files in `data/` during Stage 11), no facial recognition/biometrics, camera-scoped ByteTrack IDs, encrypted URIs. |
| 8 | **System Regression & Build Integrity** | **`STRONG`** | `pytest tests/backend tests/test_system.py`: `113 passed, 0 failed`; `npm run build`: passed; `vitest`: `5 passed, 0 failed`; zero production code changes. |

---

## 2. Seven-Point Scientific Conclusion

1. **ATZRI 7+1 Mechanically Works as Designed — With an Explicit Lag Trade-Off:** Controlled ablation proves multi-signal fusion + `0.5x` staleness attenuation eliminates stale-weather false alarms (`31 -> 0`) and transient noise spikes while catching all `6/6` synthetic hazard scenarios, at a measured `7.33`-step EMA smoothing delay.
2. **Real-World Crowd-Hazard Recall Remains Unverified:** Available local clips contain only benign low-count scenes (`9/9` specificity, `0` false alerts), so real-world crowd-crush sensitivity/F1 and multi-annotator $\kappa$ require future annotated hazardous pedestrian datasets.
3. **Multi-Object Tracking Accuracy (MOTA/IDF1/HOTA) is Unmeasured:** Standard MOT17 evaluation was blocked by the monolithic `5.86 GB` dataset distribution (`HTTP 404` on individual sequences) and remains an open gap.
4. **CPU Scheduling & Concurrency Control Are Production-Solid:** `AdaptiveCameraScheduler(max_concurrent=4)` prevents thread thrashing, queue drops, timeouts, and camera starvation across `N=1..6` streams (`25/25` trials clean).
5. **PyTorch CPU Outperforms ONNX Runtime 3.09x Here:** On Intel Core i7-1360P Windows CPU, `models/person-detector.pt` (`15.97 FPS`, `539.5 MB` RSS) is substantially faster and leaner than `models/person-detector.onnx` (`5.16 FPS`, `1051.5 MB` RSS).
6. **Predictive AI Superiority Is Rejected:** Consistent with Stage 8–9 findings, heuristic short-horizon forecasting does not outperform simple persistence/linear baselines and is excluded from defended research claims.
7. **System & Privacy Integrity Confirmed:** All `113` backend/system tests and `5` frontend Vitest checks pass with zero production code modifications and zero runtime media persistence.

---

## 3. Stage 11 Deliverable Index

- **Protocol & Feasibility:** [stage11_0_experimental_protocol.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_0_experimental_protocol.md), [stage11_1_mot17_tracking_protocol.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_1_mot17_tracking_protocol.md), [stage11_1_mot17_tracking_results.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_1_mot17_tracking_results.md)
- **ATZRI Ablation:** [stage11_2_atzri_ablation_protocol.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_2_atzri_ablation_protocol.md), [stage11_2_atzri_ablation_results.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_2_atzri_ablation_results.md)
- **Human-Labelled Video:** [stage11_3_annotation_guidelines.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_3_annotation_guidelines.md), [stage11_3_human_labelled_validation.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_3_human_labelled_validation.md)
- **CPU Benchmarks & Stats:** [stage11_4_cpu_benchmark_protocol.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_4_cpu_benchmark_protocol.md), [stage11_4_cpu_benchmark_results.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_4_cpu_benchmark_results.md), [stage11_5_statistical_validation.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_5_statistical_validation.md)
- **Contributions & Regression:** [stage11_6_research_contribution_verification.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_6_research_contribution_verification.md), [stage11_7_final_regression.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_7_final_regression.md)
- **Figures (`docs/figures/`):** [stage11_2_atzri_ablation_f1_fpr.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/stage11_2_atzri_ablation_f1_fpr.png), [stage11_2_atzri_stability_delay.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/stage11_2_atzri_stability_delay.png), [stage11_4_cpu_scaling_fps.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/stage11_4_cpu_scaling_fps.png), [stage11_4_cpu_latency_tail.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/stage11_4_cpu_latency_tail.png)
