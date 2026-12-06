# Final Recommended Research Title

**Primary Academic Title:**
> CrowdGuard AI: Design and Experimental Evaluation of a CPU-Efficient Privacy-Preserving Crowd Monitoring System with ATZRI-Based Risk Assessment

**Rationale:** Retains the `CrowdGuard AI` product identity, accurately scopes the paper to system design and CPU-based experimental evaluation with ATZRI risk scoring, and avoids unverified claims of stampede prediction, superior forecasting, or real-world emergency detection.


---

# Abstract & Introduction Outline (For PaperOrchestra Drafting)

## Abstract Outline (`<= 250` words target)
1. **Context & Problem:** Video crowd monitoring often relies on GPU-heavy models, persistent video storage, or biometric/Re-ID tracking, while raw occupancy thresholds miss sub-capacity counterflow, restricted-zone intrusion, and environmental stress.
2. **System Design:** Present CrowdGuard AI, a CPU-only, zero-persistence web platform combining YOLOv8n + camera-scoped ByteTrack, Farneback per-zone flow, an Adaptive Camera Scheduler (`max_concurrent=4` priority-aging), and ATZRI `7+1` temporal risk scoring.
3. **Experimental Scope:** Report `COCO128` detection (`126` images, `AP50=0.6360`), `n=5` multi-stream CPU benchmarks (`15.97 FPS` at `N=1`, `30.40 FPS` aggregate at `N=4`, `3.09x` PyTorch vs. default ONNX), `10`-scenario mechanistic ATZRI ablation (`6/6` hazards, `31 -> 0` stale-weather FP), EMA stability simulation (`~55%` noise SD cut), and benign-video specificity (`9/9 = 1.0000`).
4. **Honest Scope:** Note that `MOT17` tracking accuracy and real-world hazardous crowd recall remain unvalidated, and heuristic trend forecasting is excluded from defended claims.

## Introduction Outline
1. **Motivation:** Privacy risks + CPU deployment constraints + multi-signal crowd dynamics.
2. **Gap in Existing Systems:** Heavy GPU density counters (CSRNet/DM-Count) vs. privacy-invasive Re-ID vs. raw headcount thresholds.
3. **Contributions:** (a) Priority-aging CPU scheduler (`RQ1`); (b) ATZRI `7+1` non-diluting fusion & staleness attenuation (`RQ2`); (c) RAM-only zero-persistence privacy architecture (`RQ3`); (d) Quantified EMA stability–lag trade-off (`RQ4`).


---

# Problem Statement (Frozen)

See full analysis in [stage14_2_problem_statement.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage14_2_problem_statement.md).
- **Challenges:** (1) Privacy exposure from disk video/biometrics; (2) Commodity CPU compute limits; (3) Blindness of occupancy-only thresholds to counterflow/intrusion/weather; (4) Need for explainable temporal scoring; (5) Need for multi-venue operational dispatch.
- **Boundary:** Distinguishes established literature challenges from what CrowdGuard AI experimentally demonstrates (CPU scheduling, RAM-only privacy, mechanistic ATZRI `7+1`, EMA trade-off) vs. open gaps (real-world emergency recall, `MOT17`, dense counting).


---

# Research Questions and Hypotheses (Frozen)

1. **RQ1:** Can an adaptive inference scheduler (`AdaptiveCameraScheduler`) support resource-bounded multi-camera crowd monitoring on CPU hardware (`N=1..6`, `0` starvation, `0` timeouts)? -> **`EXPERIMENTALLY SUPPORTED`** (`n=5` trials/config).
2. **RQ2:** Does ATZRI `7+1` respond differently from occupancy-only scoring across multi-signal controlled scenarios and suppress stale-weather false alarms? -> **`MECHANISTICALLY SUPPORTED`** (`10` synthetic scenarios; benign video specificity `1.0000`; real hazard recall `NOT VALIDATED`).
3. **RQ3:** Can camera-scoped ByteTrack and RAM-only `FrameRingBuffer` operate without persistent camera media or biometrics? -> **`EXPERIMENTALLY SUPPORTED` (architectural/runtime)** (`0` biometric imports, `0` Stage 11–13 media writes).
4. **RQ4:** What trade-offs exist between EMA temporal smoothing (`alpha=0.35`), boundary noise suppression, and alert responsiveness? -> **`EXPERIMENTALLY SUPPORTED` (simulation)** (`55%` noise SD cut, flips `25->1`, `+1` step `HIGH`, `+5` steps `CRITICAL`).

Full hypotheses and variables in [stage14_3_research_questions_hypotheses.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage14_3_research_questions_hypotheses.md).


---

# System Architecture (Frozen)

Production pipeline (`backend/`, `vision/`, `frontend/`):
- **Ingestion:** `CameraStreamWorker` (`FrameRingBuffer(maxlen=90)`) and `MobileIngestWorker` (`FrameRingBuffer(maxlen=60)`), RAM-only.
- **Detection & Tracking:** `PersonTracker` (`models/person-detector.pt` / `.onnx`, `classes=[0]`, `bytetrack.yaml`), camera-scoped integer IDs.
- **Motion & Zones:** `CrowdAnalyticsEngine` (polygon zones, tripwires) + `PerZoneMotionAnalyzer` (Farneback optical flow, `flow_width=240`).
- **Risk Engine:** `ATZRIEngine` (`7+1` fusion, `0.5x` stale attenuation, EMA `alpha=0.35`, `3`-pt hysteresis).
- **Scheduling:** `AdaptiveCameraScheduler(max_concurrent=4)`, priority-aware FIFO + `100 ms/level` aging, stride `1/2/3`.
- **Control Room & Dispatch:** FastAPI + SQLite WAL (`42` Alembic tables), `9` RBAC roles, P1–P4 alerts, one-time-token Responder PWA.

Full Mermaid diagram and module map in [stage14_4_system_architecture_methodology.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage14_4_system_architecture_methodology.md).


---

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


---

# PaperOrchestra Drafting Instructions (Mandatory Constraints)

When supplying `research/manuscript_package/` to Google Research PaperOrchestra for drafting, enforce all **12 rules** strictly:

1. **Use only verified evidence in this package.** Do not pull unverified numbers from memory or superseded earlier drafts.
2. **Never invent experimental metrics.** Use only exact figures from `results_tables.md` and `docs/stage14_7_final_results_tables_figures.md`.
3. **Never invent references or DOIs.** Cite only the `8` verified references in `verified_references.md`.
4. **Never claim real-world hazard detection sensitivity.** Stage 11.3 evaluated `9` benign `1.0 s` windows (`0` hazard clips); sensitivity/recall/F1 on real emergencies are `NOT VALIDATED`.
5. **Never claim `MOT17` tracking performance.** `MOT17` was `NOT EVALUATED` due to the `5.86 GB` monolithic archive; do not report MOTA, IDF1, or HOTA.
6. **Never claim `PredictiveCongestionEngine` is superior.** It underperformed `Persistence` and `10-Step Linear Trend` baselines and is excluded from defended contributions.
7. **Clearly distinguish synthetic experiments from real-world evaluation.** Label Stage 11.2 (`10` scenarios) explicitly as **controlled mechanistic ablation** with algorithm-coupled labels.
8. **Explain the CPU-specific nature of benchmark findings.** State that `15.97`–`30.72 FPS` and the `3.09x` PyTorch vs. default ONNX comparison apply only to the tested `Intel Core i7-1360P` CPU and shipped default runtime settings.
9. **Explain privacy as application-level architectural evidence.** Distinguish verified RAM-only `FrameRingBuffer` and zero-biometric code controls from unverified external pen-testing or formal GDPR/DPDP legal certification.
10. **Preserve the limitations and threats-to-validity section.** Include every item from `limitations.md` without softening negative findings.
11. **Use only the verified figures and captions.** Reference `docs/figures/manuscript/fig1`–`fig4.png` (`fig3` updated at 300 DPI).
12. **Avoid claiming that individual standard algorithms are novel.** Frame YOLOv8n, ByteTrack, Farneback optical flow, EMA, and RBAC as standard building blocks combined into an **applied systems and privacy-by-design contribution**.
