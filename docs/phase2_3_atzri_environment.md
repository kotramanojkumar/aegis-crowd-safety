# Phase 2.3: Environmental Intelligence Integration with ATZRI

## 1. Baseline ATZRI Formula (Pre-Phase 2.3)

$$R_{\text{cam}} = 100 \times (w_D D + w_O O + w_M M + w_F F + w_Z Z + w_E E + w_P P)$$

Default normalized camera weights: `wD=0.20`, `wO=0.18`, `wM=0.15`, `wF=0.12`, `wZ=0.18`, `wE=0.07`, `wP=0.10` (`sum = 1.0`), with 3-point hysteresis (`25 / 50 / 75`) and reliability-attenuated EMA (`eff_alpha = ema_alpha * clamp(reliability, 0.15, 1.0)`).

## 2. Multi-Signal Extension

1. **Correlated Thermal Fusion (No Double-Counting):** Temperature (`°C`) and relative humidity (`%`) are fused via the Rothfusz Heat Index (`compute_heat_index_c`), taking `max(heat_index_c, apparent_temperature_c)` as a **single** normalized `thermal` stress score (`27°C -> 0.0`, `42°C -> 1.0`).
2. **Independent Hazard Domains:** `thermal`, `aqi` (`US AQI 50 -> 0.0`, `250 -> 1.0`), and `weather` (WMO storm/heavy rain codes `>= 63` / `>= 95`) combine as `Env = min(1.0, 0.7 * max(active) + 0.3 * mean(active))`.
3. **Safety-Preserving Combination:**
   $$R_{\text{raw}} = \min(100.0,\; R_{\text{cam}} + w_{\text{env}} \times 100 \times \text{Env} \times f_{\text{fresh}})$$
   where `w_env = 0.15` (configurable) and `f_fresh = 1.0` (fresh) or `0.5` (stale).
   - **Critical Camera Guarantee:** Because `env_contribution >= 0`, calm weather (`Env = 0`) can **never** reduce `R_cam` or override a critical camera condition.
   - **Missing/Stale Handling:** Unavailable (`missing`, `quality=0.0`) or outdated (`stale`, `quality=0.4`) feeds are explicitly flagged in `env_status`, `env_quality`, `env_source`, `env_timestamp`, and `reasons`—never silently treated as zero risk.

## 3. Reproducible Comparative Evaluation

Run via `pytest tests/backend/test_atzri_environment.py -v`:

| Scenario | Camera Score (`R_cam`) | Baseline ATZRI | Multi-Signal ATZRI | Env Contribution | `env_status` |
|---|---:|---:|---:|---:|---|
| **Normal Crowd + Mild Weather (23°C, AQI 35)** | 15.7 | 15.7 (LOW) | 15.7 (LOW) | +0.0 | `fresh` |
| **Moderate Crowd + Extreme Heat/AQI/Storm (41°C, AQI 240, Code 95)** | ~31.0 | ~31.0 (MODERATE) | ~46.0 (MODERATE) | +15.0 | `fresh` |
| **Stale Hot Weather (`stale=True`)** | 12.7 | 12.7 (LOW) | ~20.2 (LOW) | Attenuated (0.5×) | `stale` |
| **Missing Weather Feed (`available=False`)** | 12.7 | 12.7 (LOW) | 12.7 (LOW, flagged) | +0.0 (`quality=0.0`) | `missing` |
| **Critical Danger Zone + Calm Weather (20°C, AQI 20)** | >= 75.0 | CRITICAL | CRITICAL (>= `R_cam`) | +0.0 | `fresh` |
