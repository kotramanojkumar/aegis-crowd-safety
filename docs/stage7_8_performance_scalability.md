# Stage 7.8 — Performance & Scalability Experiment Report

**Objective:** Measure multi-trial CPU scalability across `N=1, 2, 4` streams (`2` trials each) and `N=6` maximum feasible stress (`1` trial) on `samples/demo_crowd.mp4` (`models/person-detector.pt`).  
**Command:** `.\.venv\Scripts\python.exe experiments/stage7/run_stage7_8_9_scale_e2e.py`  
**Result Artifacts:** `experiments/stage7/stage7_8_scalability.csv`, `experiments/stage7/stage7_8_9_results.json`, `docs/figures/stage7_scalability_fps_latency.png`

---

## 1. Multi-Trial CPU Scalability Measurements (`6.0s` sustained per trial)

| Streams (`N`) | Trial | Agg FPS | Per-Cam FPS Mean | p50 / p95 / p99 (ms) | Drops / Timeouts | Adaptive Skips | Peak Conc | CPU Mean | RSS Start → End (MB) |
| :---: | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| **1** | 1 | 12.0 | 12.00 | `34.25 / 40.90 / 46.47` | `0 / 0` | `0` | `1/4` | 54.8% | `378.58 → 506.77` |
| **1** | 2 | 10.7 | 10.70 | `35.68 / 52.79 / 181.55` | `0 / 0` | `1` | `1/4` | 54.6% | `417.64 → 517.68` |
| **2** | 1 | 16.4 | 8.20 | `67.55 / 78.93 / 572.67` | `0 / 0` | `0` | `2/4` | 59.8% | `440.14 → 631.27` |
| **2** | 2 | 16.7 | 8.35 | `66.22 / 75.00 / 747.13` | `0 / 0` | `0` | `2/4` | 58.7% | `486.99 → 658.11` |
| **4** | 1 | 20.6 | 5.15 | `94.06 / 112.41 / 1175.19` | `0 / 0` | `100` | `4/4` | 58.7% | `515.06 → 915.79` |
| **4** | 2 | 20.7 | 5.17 | `87.62 / 97.02 / 1076.85` | `0 / 0` | `105` | `4/4` | 59.7% | `623.30 → 982.27` |
| **6** | 1 | 20.9 | 3.48 | `106.07 / 522.93 / 1105.63` | `4 / 4` | `221` | `4/4` | 58.5% | `676.92 → 1217.08` |

## 2. WebSocket Latency & Scalability Ceiling
- **WebSocket `/ws/live` First Frame Latency:** `0.23–0.44 ms` in `TestClient` (`telemetry.update`).
- **Ceiling Observation:** On this 12-core/16-thread i7-1360P CPU (`max_concurrent=4`), aggregate throughput plateaus near `~20.7–20.9 FPS` at `N=4–6`, with `N=6` triggering stride-3 adaptive skipping (`221` skips) and `4` bounded scheduler timeouts (`peak_conc=4/4` strictly enforced). Results are not extrapolated beyond `N=6`.
