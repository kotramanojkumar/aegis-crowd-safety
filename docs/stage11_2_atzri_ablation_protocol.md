# Stage 11.2 — ATZRI 7-Configuration Ablation Protocol

**Date:** 2026-12-06  
**Script:** [run_stage11_2_atzri_ablation.py](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/run_stage11_2_atzri_ablation.py)  
**Outputs:** [stage11_2_atzri_ablation.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_2_atzri_ablation.json), [stage11_2_atzri_ablation_summary.csv](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_2_atzri_ablation_summary.csv)

---

## 1. Purpose and Isolation

To quantify the contribution and trade-offs of each component of ATZRI (`vision/atzri.py`) without modifying production code, Config **G** invokes the unmodified `vision.atzri.ATZRIEngine` (`wD=0.20, wO=0.18, wM=0.15, wF=0.12, wZ=0.18, wE=0.07, wP=0.10, env_weight=0.15, ema_alpha=0.35, window_size=15`), while Configs **A–F** are evaluated via an isolated research-only `AblationATZRIAdapter` inside `experiments/stage11/`.

---

## 2. Evaluated Configurations (A–G)

| Config | Description | Active Signals | Temporal EMA / Hysteresis | Env Risk | Staleness Attenuation (`0.5x`) |
|---|---|---|---|---|---|
| **A** | Occupancy-only baseline | `O` | No (raw threshold) | No | N/A |
| **B** | Occupancy + Density | `O, D` (renormalized) | No (raw threshold) | No | N/A |
| **C** | B + Motion + Flow | `D, O, M, F` (renormalized) | No (raw threshold) | No | N/A |
| **D** | C + Zone Sensitivity | `D, O, M, F, Z, E` (renormalized) | No (raw threshold) | No | N/A |
| **E** | D + Temporal Persistence + EMA + Hysteresis | `D, O, M, F, Z, E, P` | Yes (`alpha=0.35`, 3-pt band) | No | N/A |
| **F** | E + Environmental Risk (No Attenuation) | `D..P` + `Env` | Yes | Yes | **No (`1.0x`)** |
| **G** | Complete Production ATZRI | `D..P` + `Env` | Yes | Yes | **Yes (`0.5x`)** |

---

## 3. Controlled Scenarios (`N = 10` scenarios × `40` steps = `400` steps/config, `seed = 42`)

1. `S1_normal_steady`: Steady benign crowd (`occ=5–7/20`, all 40 steps negative).
2. `S2_high_occupancy_ramp`: Benign (`t=0..11`) followed by high-occupancy/density ramp (`t=12..39`, 28 positive steps).
3. `S3_counterflow_bottleneck`: Moderate occupancy (`occ=11/20`) in `entry_exit` zone with opposing flow (`M=0.82, F=0.88`, `t=10..31`, 22 positive steps).
4. `S4_restricted_intrusion`: Low-moderate occupancy (`occ=6/20`) in `restricted` zone (`M=0.72, F=0.65`, `t=10..29`, 20 positive steps).
5. `S5_panic_motion_surge`: Moderate occupancy (`occ=10/20`) with sudden agitation (`M=0.92, F=0.88`, `t=12..31`, 20 positive steps).
6. `S6_transient_noise_spike`: 2-frame detector jump (`occ=16/20` at `t=15,16`, `reliability=0.45`, all 40 steps negative).
7. `S7_boundary_oscillation`: Alternating boundary values (`occ=9/10`, `M=0.42/0.48`, all 40 steps negative).
8. `S8_severe_weather_fresh`: Moderate-high crowd (`occ=12/20`) + fresh severe weather (`42°C, 70% RH, AQI 220, severe_weather=True`, `t=10..33`, 24 positive steps).
9. `S9_stale_weather_benign`: Benign-moderate crowd (`occ=9/20`) + **stale** severe weather (`stale=True`, all 40 steps negative).
10. `S10_sustained_exit_crush`: Sustained `entry_exit` crush (`occ=16/20, D=3.3/3.5, M=0.75, F=0.80`, `t=8..35`, 28 positive steps).

Total ground-truth positives: `142` steps (`6` hazard scenarios); ground-truth negatives: `258` steps. Prediction positive is `risk_level in {"HIGH", "CRITICAL"}`.
