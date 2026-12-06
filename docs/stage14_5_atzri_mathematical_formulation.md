# Stage 14.5 — Exact ATZRI Mathematical Formulation

**Date:** 2026-12-06  
**Verified Source:** [vision/atzri.py](file:///C:/Users/manoj/Desktop/HACKATHON/vision/atzri.py) (post-Stage 13.1 clamping fix)

---

## 1. Seven Normalized Primary Camera Factors ($\in [0, 1]$)

Let $o \in \mathbb{Z}$ be zone occupancy, $o_{\max}$ `max_occupancy`, $\rho$ `density_sqm` (if calibrated, else fallback to $O$), $\rho_{\lim}$ `density_limit`, $m_{\text{anom}}$ `motion_anomaly`, and $f_{\text{inc}}$ `flow_inconsistency`:

$$O = \max\!\left(0.0,\; \min\!\left(1.0,\; \frac{o}{\max(1, o_{\max})}\right)\right)$$
$$D = \begin{cases} \max\!\left(0.0,\; \min\!\left(1.0,\; \frac{\rho}{\max(0.1, \rho_{\lim})}\right)\right) & \text{if } \rho \text{ is not None} \\ O & \text{otherwise} \end{cases}$$
$$M = \max(0.0,\; \min(1.0,\; m_{\text{anom}})), \qquad F = \max(0.0,\; \min(1.0,\; f_{\text{inc}}))$$
$$Z = \begin{cases} 1.0 & \text{if } \text{zone\_type} \in \{\text{restricted}, \text{danger}\} \land o > 0 \\ 0.0 & \text{otherwise} \end{cases}$$
$$E = \begin{cases} \min(1.0,\; O \cdot (0.5 + 0.5 F)) & \text{if } \text{zone\_type} \in \{\text{entry\_exit}, \text{emergency}\} \\ 0.0 & \text{otherwise} \end{cases}$$
$$P = \min\!\left(1.0,\; \frac{\left|\{v \in \mathcal{H}_{15} : v \ge 40.0\}\right|}{\max(1, \lfloor W / 2 \rfloor)}\right), \qquad W = 15,\; \lfloor W/2 \rfloor = 7$$

## 2. Weighting & Camera Score

Default weights (`ATZRIWeights.normalized()`, $\sum w_i = 1.0$): $w_D = 0.20$, $w_O = 0.18$, $w_M = 0.15$, $w_F = 0.12$, $w_Z = 0.18$, $w_E = 0.07$, $w_P = 0.10$, and $w_{\text{env}} = 0.15$ (clamped to $[0.0, 0.35]$):
$$R_{\text{cam}} = 100 \cdot \left(w_D D + w_O O + w_M M + w_F F + w_Z Z + w_E E + w_P P\right)$$

**Normal-Zone Risk Ceiling:** Because $Z=0$ and $E=0$ in `normal` zones, $R_{\text{cam}} \le 100 \cdot (1 - w_Z - w_E) = 75.0$ when environmental risk is absent.

## 3. Bounded Additive Environmental Term & Staleness Attenuation

- **Thermal Stress ($e_{\text{th}}$):** Computes Rothfusz Heat Index $HI_C$ when $T \ge 26.7^\circ\text{C}$ and $RH \ge 40\%$; takes $T_{\text{peak}} = \max(HI_C, T_{\text{apparent}})$; maps $[27^\circ\text{C}, 42^\circ\text{C}] \to [0, 1]$ (never double-counting $T$ and $RH$).
- **Air Quality ($e_{\text{aqi}}$):** Maps US AQI $[50, 250] \to [0, 1]$.
- **Severe Weather ($e_{\text{wx}}$):** $1.0$ if `severe_weather` or $\text{code} \ge 95$; $0.6$ if $\text{code} \ge 63$; else $0.0$.
- **Compounding:** $\text{Env} = \min(1.0,\; 0.7 \max(\mathcal{A}) + 0.3 \operatorname{mean}(\mathcal{A}))$ over non-null active sub-scores $\mathcal{A}$.
- **Freshness Attenuation:** $\gamma = 0.5$ if `env.stale` else $1.0$:
$$C_{\text{env}} = \begin{cases} \operatorname{round}(100 \cdot w_{\text{env}} \cdot \text{Env} \cdot \gamma,\; 1) & \text{if } \text{Env} \text{ is not None} \\ 0.0 & \text{otherwise (logged as missing)} \end{cases}$$
$$R_{\text{raw}} = \min(100.0,\; R_{\text{cam}} + C_{\text{env}})$$

## 4. Temporal EMA Smoothing & 3-Point Hysteresis

With `ema_alpha = 0.35` and `reliability` $r \in \mathbb{R}$:
$$\alpha_{\text{eff}} = \alpha \cdot \max(0.15,\; \min(1.0,\; r))$$
$$S_t = \operatorname{round}\!\left((1 - \alpha_{\text{eff}}) S_{t-1} + \alpha_{\text{eff}} R_{\text{raw},t},\; 1\right), \qquad S_0 = R_{\text{raw},0}$$
Classification (`_level_with_hysteresis`): `CRITICAL` (enter $\ge 75.0$, stay $\ge 72.0$); `HIGH` (enter $\ge 50.0$, stay $\ge 47.0$); `MODERATE` (enter $\ge 25.0$, stay $\ge 22.0$); `LOW` otherwise.
