# Stage 12.2 — Synthetic Scenario Independence Audit

**Date:** 2026-12-06  
**Audited Script:** [run_stage11_2_atzri_ablation.py](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/run_stage11_2_atzri_ablation.py)  
**Audited Outputs:** [stage11_2_atzri_ablation.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_2_atzri_ablation.json)

---

## 1. Independence Findings

Inspection of `build_scenarios(seed=42)` in `run_stage11_2_atzri_ablation.py` confirms that the Stage 11.2 synthetic ground-truth labels (`gt_hazard`) are **NOT independent** of ATZRI's input structure and thresholds:

1. **Shared Regime-Toggle Coupling:** In `S2–S5`, `S8`, and `S10`, a single boolean regime (`haz = (t_start <= t <= t_end)`) simultaneously sets ATZRI's direct input features (`occupancy`, `density_sqm`, `motion_anomaly`, `flow_inconsistency`, `environment`) **and** sets `gt_hazard = haz`.
2. **Threshold-Aware Design:** Scenarios were explicitly constructed knowing ATZRI's `HIGH >= 50.0` threshold and signal mechanics (`S6` tests `2`-frame spike + `reliability=0.45`; `S7` oscillates near `occ=9/10`; `S8` adds fresh severe weather to push marginal risk over `50.0`; `S9` tests `stale=True` staying below `50.0` under `0.5x` attenuation).
3. **Favours Complete Configuration by Construction:** `S4` (restricted intrusion), `S8` (fresh severe weather), and `S9` (stale severe weather) specifically exercise mechanisms unique to Config **G** (`Z`, `Env`, and `0.5x` staleness attenuation).
4. **Correlated Repeated Measures & Reuse:** All `7` configurations (`A–G`) are evaluated on the exact same `10` deterministic `40`-step time series (`400` total steps/config), where consecutive steps are temporally autocorrelated via `EMA` and `deque(maxlen=15)`.

---

## 2. Scenario Dependency Diagram

```mermaid
flowchart TD
    D["Scenario Author Knowledge of ATZRI Inputs & HIGH >= 50.0 Threshold"] --> G["build_scenarios(seed=42)"]
    G --> R["Regime Toggle (haz / benign / spike / stale)"]
    R -->|"Sets D, O, M, F, Z, Env, reliability"| I["ATZRI / Ablation Input Vector"]
    R -->|"Directly sets gt_hazard = True/False"| L["Synthetic Ground-Truth Label"]
    I --> E["Configs A–G Evaluation"]
    E --> M["Confusion Matrix & F1 (Coupled Internal Check)"]
    L --> M
```

---

## 3. Per-Scenario Classification

| Scenario | Positive Steps | Mechanism Tested | Independence Classification |
|---|---:|---|---|
| `S1_normal_steady` | `0/40` | Baseline calm crowd (`occ=5–7/20`) | **Purely illustrative simulation** |
| `S2_high_occupancy_ramp` | `28/40` | Ramp to `occ=20/20, D=3.8` | **Algorithm-derived label** (threshold-coupled) |
| `S3_counterflow_bottleneck` | `22/40` | `entry_exit` + `M=0.82, F=0.88` | **Algorithm-derived label** |
| `S4_restricted_intrusion` | `20/40` | `restricted` zone (`Z=1.0`) | **Algorithm-derived label** (favours `Z`-enabled configs) |
| `S5_panic_motion_surge` | `20/40` | `M=0.92, F=0.88` at `occ=10/20` | **Algorithm-derived label** |
| `S6_transient_noise_spike` | `0/40` | 2-frame jump + `reliability=0.45` | **Algorithm-derived label** (tests EMA suppression) |
| `S7_boundary_oscillation` | `0/40` | Boundary values around `47–50` | **Algorithm-derived label** (tests hysteresis) |
| `S8_severe_weather_fresh` | `24/40` | Moderate crowd + fresh severe weather | **Algorithm-derived label** (favours `Env`-enabled configs) |
| `S9_stale_weather_benign` | `0/40` | Moderate crowd + `stale=True` weather | **Algorithm-derived label** (favours `0.5x` attenuation) |
| `S10_sustained_exit_crush` | `28/40` | `entry_exit` crush (`occ=16/20, D=3.3`) | **Algorithm-derived label** |

---

## 4. Accurate Reclassification of Evidential Value

Because the labels are algorithm-coupled, Stage 11.2's `precision = 0.9899`, `specificity = 0.9961`, and `6/6` scenario recall **cannot be cited as independent real-world empirical validation**. Instead, Stage 11.2 serves as **controlled mechanistic unit/ablation verification** demonstrating that ATZRI's sub-modules (`M+F`, `Z`, `P`, `EMA`, `Env`, `0.5x` staleness attenuation) produce their intended mathematical effects and revealing real internal trade-offs (`7.33`-step EMA lag and `wZ/wE` normal-zone dilution).
