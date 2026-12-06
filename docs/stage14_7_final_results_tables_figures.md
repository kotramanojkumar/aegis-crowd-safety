# Stage 14.7 — Consolidated Results Tables and Manuscript Figures

**Date:** 2026-12-06  
**Figures Directory:** `docs/figures/manuscript/`

---

## Table 1: Hardware and Software Configuration (`stage11_0_config.json`)

| Parameter | Verified Value |
|---|---|
| OS / CPU / RAM | `Windows-11-10.0.26200-SP0` / Intel Core i7-1360P (`12` phys, `16` log cores) / `15.65 GB` RAM (`CUDA: False`) |
| Python / PyTorch / ORT | `3.14.0` / `2.14.1+cpu` / `onnxruntime 1.32.0 (CPUExecutionProvider)` |
| Vision / Backend | `ultralytics 8.4.185`, `opencv 4.14.0`, `numpy 2.5.4`, `sqlalchemy 2.1.9`, `psutil 7.2.2` |
| Models (SHA-256) | `person-detector.pt` (`5,613,764` B, `0ebbc80d...`); `person-detector.onnx` (`10,741,398` B, `5ca0add9...`) |

## Table 2: `COCO128` Strictly Paired Detection Results (`126` images, `254` GT person boxes, Stage 9)

| Backend | Precision | Recall | F1 | AP50 | mAP50–95 | Counting MAE | Inf-Only FPS |
|---|---:|---:|---:|---:|---:|---:|---:|
| PyTorch (`person-detector.pt`) | `0.8019` | `0.6535` | `0.7202` | `0.6360` | `0.4772` | `0.5952` | `13.15` |

## Table 3: CPU PyTorch vs. ONNX (`N=1` stream, `n=5` trials, `stage11_4_cpu_benchmarks.json`)

| Backend | Agg FPS Mean ± SD | 95% $t$-CI ($df=4$) | `p50` / `p95` / `p99` (ms) | Mean CPU% | Peak RSS (MB) | Speedup (Welch $t$) |
|---|---:|---|---:|---:|---:|---|
| `pytorch_n1` | `15.967 ± 1.758` | `[13.784, 18.150]` | `61.11 / 78.51 / 102.36` | `60.66%` | `539.48` | **`3.09x`** ($t=13.605, p<0.001$) |
| `onnx_n1` | `5.164 ± 0.249` | `[4.855, 5.474]` | `184.45 / 224.73 / 240.33` | `57.55%` | `1051.54` | Baseline (`1.00x`) |

## Table 4: Multi-Camera CPU Throughput & Scheduler Health (`n=5` trials/config, `max_concurrent=4`)

| Config | Agg FPS Mean ± SD | Per-Cam FPS Mean ± SD | `p95` (ms) | CPU% | Peak RSS (MB) | Skips (5-trial sum) | Timeouts / Drops / Starved | Cleanup |
|---|---:|---:|---:|---:|---:|---:|---|---|
| `pytorch_n1` | `15.967 ± 1.758` | `15.967 ± 1.758` | `78.51` | `60.66%` | `539.48` | `0` | `0 / 0 / 0` | `5/5` |
| `pytorch_n2` | `21.404 ± 2.354` | `10.702 ± 1.177` | `107.09` | `64.11%` | `735.18` | `80` | `0 / 0 / 0` | `5/5` |
| `pytorch_n4` | `30.400 ± 3.267` | `7.600 ± 0.817` | `153.15` | `84.95%` | `941.64` | `1,062` | `0 / 0 / 0` | `5/5` |
| `pytorch_n6` | `30.718 ± 2.384` | `5.120 ± 0.397` | `155.70` | `100.00%` | `1108.86` | `1,546` | `0 / 0 / 0` | `5/5` |

## Table 5: Controlled ATZRI Mechanistic Ablation (`10` synthetic scenarios, `400` steps/config, `stage11_2_atzri_ablation.json`)

| Config | Sensitivity | Specificity | Precision | F1 | False HIGH Rate | Scenarios Detected | Mean Delay (steps) | Level Flips |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **A** (Occ only) | `0.8592` | `0.9147` | `0.8472` | `0.8531` | `0.0853` | `5/6` | `0.00` | `53` |
| **B** (Occ+Dens) | `0.8592` | `0.9147` | `0.8472` | `0.8531` | `0.0853` | `5/6` | `0.00` | `63` |
| **C** (+Motion+Flow) | `0.8592` | `0.9922` | `0.9839` | `0.9173` | `0.0078` | `5/6` | `0.00` | `14` |
| **D** (+Zone) | `0.6479` | `1.0000` | `1.0000` | `0.7863` | `0.0000` | `4/6` | `1.50` | `14` |
| **E** (+EMA/P/Hyst) | `0.5704` | `0.9961` | `0.9878` | `0.7232` | `0.0039` | `5/6` | `7.40` | `17` |
| **F** (+Env, No Stale Atten) | `0.6901` | `0.8760` | `0.7538` | `0.7206` | `0.1240` | `6/6` | `7.33` | `19` |
| **G** (Complete ATZRI) | `0.6901` | `0.9961` | `0.9899` | `0.8133` | `0.0039` | `6/6` | `7.33` | `18` |

## Table 6: Isolated EMA Responsiveness (`stage12_5_ema_simulation.json`)

| `alpha` | Step to `HIGH` | Step to `CRIT` | Ramp Lag (`HIGH`/`CRIT`) | Recovery (`Clear HIGH`/`LOW`) | Noise SD Ratio | Noise Flips (Hyst/No-Hyst) |
|---:|---:|---:|---:|---:|---:|---|
| `0.20` | `3` | `11` | `4 / 5` | `3 / 15` | `0.303` | `0 / 0` |
| **`0.35` (Prod)** | **`1`** | **`5`** | **`2 / 2`** | **`1 / 8`** | **`0.450`** | **`1 / 5`** |
| `0.50` | `0` | `3` | `1 / 1` | `1 / 4` | `0.583` | `7 / 7` |
| `0.70` | `0` | `2` | `1 / 0` | `0 / 2` | `0.748` | `13 / 17` |
| `1.00` (Raw) | `0` | `0` | `0 / 0` | `0 / 0` | `1.002` | `19 / 25` |

## Table 7: Privacy Verification Summary (Stages 11.7, 12.6, 13.7)

| Control | Verification Method | Measured Status |
|---|---|---|
| No facial recognition / biometrics | Source scan (`vision/`, `backend/app/`) | `0` biometric/face imports |
| Camera-scoped anonymous tracking | `PersonTracker` instantiation audit | Per-worker `bytetrack.yaml` (`classes=[0]`), no Re-ID |
| Zero runtime camera media writes | `data/` FS scan (`2026-12-06`) & code audit | `0` `cv2.imwrite`/`VideoWriter` calls; `0` new media files |
| Aggregate-only DB persistence | `vision_bridge.py` & `models.py` | Only `OccupancySnapshot` persisted with `retention_days` pruning |

## Table 8: Software Regression Summary (Stage 13.9)

| Suite | Command | Result |
|---|---|---|
| Backend & System Pytest | `.\.venv\Scripts\python.exe -m pytest tests/backend tests/test_system.py -q` | **`116 passed, 0 failed`** (`109.29 s`) |
| Frontend Build | `cd frontend; npm run build` | **Passed** (`tsc -b && vite build`, `4.27 s`) |
| Frontend Unit Tests | `cd frontend; npx vitest run` | **`5 passed, 0 failed`** (`414 ms`) |

## Table 9: Claim-to-Evidence Summary

See [stage13_8_final_claim_evidence_matrix.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage13_8_final_claim_evidence_matrix.md): `2` `EXPERIMENTALLY SUPPORTED`, `3` `MECHANISTICALLY SUPPORTED`, `1` `PARTIALLY SUPPORTED`, `3` `VERIFIED IMPLEMENTATION`, `2` `NOT VALIDATED` (tracking accuracy, real hazard recall), `1` `UNSUPPORTED` (`PredictiveCongestionEngine`).

---

## Manuscript Figures (`docs/figures/manuscript/`)

1. [fig1_cpu_throughput_scaling.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/manuscript/fig1_cpu_throughput_scaling.png) — CPU multi-stream aggregate vs. per-camera FPS (`n=5` trials).
2. [fig2_cpu_latency_percentiles.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/manuscript/fig2_cpu_latency_percentiles.png) — `p50/p95/p99` in-slot inference latency (`n=5` trials).
3. [fig3_atzri_ablation_mechanistic.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/manuscript/fig3_atzri_ablation_mechanistic.png) — Controlled ATZRI `A–G` mechanistic ablation (`400` steps/config).
4. [fig4_ema_stability_responsiveness.png](file:///C:/Users/manoj/Desktop/HACKATHON/docs/figures/manuscript/fig4_ema_stability_responsiveness.png) — EMA noise attenuation vs. step-rise delay across `alpha in [0.20, 1.00]`.
