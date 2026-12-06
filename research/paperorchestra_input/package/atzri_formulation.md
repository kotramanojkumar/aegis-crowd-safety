# ATZRI 7+1 Mathematical Formulation (Complete & Verified)

**Verified Source:** `vision/atzri.py` (lines `22–232`, post-Stage 13.1 lower-bound clamping).

---

## 1. Seven Normalized Primary Camera Factors ($\in [0.0, 1.0]$)

Let $o \in \mathbb{Z}$ be zone occupancy, $o_{\max}$ `max_occupancy`, $\rho$ `density_sqm` (if calibrated, else fallback to $O$), $\rho_{\lim}$ `density_limit`, $m_{\text{anom}}$ `motion_anomaly`, and $f_{\text{inc}}$ `flow_inconsistency`:

$$O = \max\!\left(0.0,\; \min\!\left(1.0,\; \frac{o}{\max(1, o_{\max})}\right)\right)$$
$$D = \begin{cases} \max\!\left(0.0,\; \min\!\left(1.0,\; \frac{\rho}{\max(0.1, \rho_{\lim})}\right)\right) & \text{if } \rho \text{ is not None} \\ O & \text{otherwise} \end{cases}$$
$$M = \max(0.0,\; \min(1.0,\; m_{\text{anom}})), \qquad F = \max(0.0,\; \min(1.0,\; f_{\text{inc}}))$$
$$Z = \begin{cases} 1.0 & \text{if } \text{zone\_type} \in \{\text{restricted}, \text{danger}\} \land o > 0 \\ 0.0 & \text{otherwise} \end{cases}$$
$$E = \begin{cases} \min(1.0,\; O \cdot (0.5 + 0.5 F)) & \text{if } \text{zone\_type} \in \{\text{entry\_exit}, \text{emergency}\} \\ 0.0 & \text{otherwise} \end{cases}$$
$$P = \min\!\left(1.0,\; \frac{\left|\{v \in \mathcal{H}_{15} : v \ge 40.0\}\right|}{\max(1, \lfloor W / 2 \rfloor)}\right), \qquad W = 15,\; \lfloor W/2 \rfloor = 7$$

---

## 2. Weighting & Camera Score

Default weights (`ATZRIWeights.normalized()`, $\sum w_i = 1.0$): $w_D = 0.20$, $w_O = 0.18$, $w_M = 0.15$, $w_F = 0.12$, $w_Z = 0.18$, $w_E = 0.07$, $w_P = 0.10$, and $w_{\text{env}} = 0.15$ (clamped to $[0.0, 0.35]$):

$$R_{\text{cam}} = 100 \cdot \left(w_D D + w_O O + w_M M + w_F F + w_Z Z + w_E E + w_P P\right)$$

**Normal-Zone Ceiling:** For `zone_type == "normal"`, $Z = 0$ and $E = 0$, capping $R_{\text{cam}} \le 100 \cdot (1 - w_Z - w_E) = 75.0$ when environmental stress is absent.

---

## 3. Rothfusz Heat Index & Non-Double-Counted Environmental Compounding (`+1`)

Let $T_C$ be `temperature_c` and $RH$ be `humidity_pct` (`compute_heat_index_c`):
- If $T_C < 26.7^\circ\text{C}$ or $RH < 40.0\%$: $HI_C = \operatorname{round}(T_C, 2)$.
- Otherwise, with $T_F = \frac{9}{5} T_C + 32$ and $R = \max(0.0, \min(100.0, RH))$:
$$HI_F = -42.379 + 2.04901523\,T_F + 10.14333127\,R - 0.22475541\,T_F R - 0.00683783\,T_F^2 - 0.05481717\,R^2 + 0.00122874\,T_F^2 R + 0.00085282\,T_F R^2 - 0.00000199\,T_F^2 R^2$$
$$HI_C = \operatorname{round}\!\left((HI_F - 32) \cdot \frac{5}{9},\; 2\right)$$

Environmental sub-scores (`normalized_risk`, when `available == True`):
- **Thermal stress:** $T_{\text{peak}} = \max(\{v \in \{HI_C, T_{\text{apparent}}\} : v \text{ is not None}\})$, $e_{\text{th}} = \operatorname{round}(\max(0.0, \min(1.0, (T_{\text{peak}} - 27.0) / 15.0)), 3)$.
- **Air quality:** $e_{\text{aqi}} = \operatorname{round}(\max(0.0, \min(1.0, (\text{us\_aqi} - 50.0) / 200.0)), 3)$.
- **Severe weather:** $e_{\text{wx}} = 1.0$ if `severe_weather` or $\text{weather\_code} \ge 95$; $0.6$ if $\text{weather\_code} \ge 63$; else $0.0$.
- **Compounding:** Over non-null active sub-scores $\mathcal{A} = \{v \in \{e_{\text{th}}, e_{\text{aqi}}, e_{\text{wx}}\} : v \text{ is not None}\}$:
$$\text{Env} = \operatorname{round}\!\left(\min\!\left(1.0,\; 0.7 \max(\mathcal{A}) + 0.3 \cdot \frac{\sum \mathcal{A}}{|\mathcal{A}|}\right),\; 3\right)$$
- **Staleness Attenuation ($\gamma = 0.5$ if `env.stale` else $1.0$):**
$$C_{\text{env}} = \begin{cases} \operatorname{round}(100.0 \cdot w_{\text{env}} \cdot \text{Env} \cdot \gamma,\; 1) & \text{if } \text{Env is not None} \\ 0.0 & \text{otherwise (logged as missing)} \end{cases}$$
$$R_{\text{raw}} = \min(100.0,\; R_{\text{cam}} + C_{\text{env}})$$

---

## 4. Temporal EMA Smoothing & 3-Point Hysteresis

With `ema_alpha = 0.35` and `reliability` $r \in \mathbb{R}$:
$$\alpha_{\text{eff}} = \alpha \cdot \max(0.15,\; \min(1.0,\; r))$$
$$S_t = \operatorname{round}\!\left((1.0 - \alpha_{\text{eff}}) S_{t-1} + \alpha_{\text{eff}} R_{\text{raw},t},\; 1\right), \qquad S_0 = R_{\text{raw},0}$$

Classification (`_level_with_hysteresis`):
- `CRITICAL`: $S_t \ge 75.0$ (or $S_t \ge 72.0$ if $L_{t-1} = \text{CRITICAL}$)
- `HIGH`: $S_t \ge 50.0$ (or $S_t \ge 47.0$ if $L_{t-1} = \text{HIGH}$)
- `MODERATE`: $S_t \ge 25.0$ (or $S_t \ge 22.0$ if $L_{t-1} = \text{MODERATE}$)
- `LOW`: otherwise.
