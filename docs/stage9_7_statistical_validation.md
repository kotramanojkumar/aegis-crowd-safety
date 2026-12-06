# Stage 9.7 — Statistical & Cross-Dataset Validation Report

**Objective:** Summarize sample sizes, distributions, temporal dependence, dataset biases, and generalization limits across all CrowdGuard AI evaluations.

---

## 1. Cross-Dataset & Multi-Trial Statistical Summary

| Evaluation | Sample Size (`N`) | Key Descriptive Statistics | Dependence / Bias / Generalization Notes |
| :--- | :---: | :--- | :--- |
| **COCO128 Paired Detection** | `126` images (`254` GT boxes) | `AP50=0.6360`, `mAP50–95=0.4772`, Counting `MAE=0.5952` | Independent images, but small subset (`61` person-pos); biased toward everyday scenes rather than dense stadiums |
| **Sample Video Continuity** | `2` videos (`60` + `80` frames) | PyTorch+ByteTrack `19.05–19.12 FPS` vs ONNX `5.96–6.30 FPS` | Consecutive frames from the same video are **temporally correlated** (not `140` independent observations) |
| **Physical USB Webcam** | `1` camera (`6.0s` + `8.0s` dual) | `14.1 FPS` single, `13.1 FPS` dual, `0` drops | Single office/room lighting; does not generalize to night/rain/outdoor CCTV |
| **CPU Scalability (`n=5` trials)** | `15` runs (`5` × `N=1,2,4`) | `N=1`: `4.46±0.65` (`IQR 0.9`), `N=2`: `6.72±0.11` (`IQR 0.2`), `N=4`: `10.60±0.45` (`IQR 0.8`) FPS | Thermal throttling reduces back-to-back laptop CPU throughput vs rested runs |
| **Predictive AI Untouched Test** | `112` chronological steps | `10-Step Linear Trend` (`MAE 1.966/3.140/5.214`) beats `PredictiveCongestionEngine` (`2.295/4.982/8.062`) | Synthetic sinusoidal + surge series; sequential steps are autocorrelated |
