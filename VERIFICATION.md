# Verification Report

- **Test Suite (`pytest tests/backend -v`):** **23 passed** in `16.13s` (auth, security checklist, cameras & USB probe, mobile WS pairing, groups, zones/tripwires, per-zone motion isolation, ATZRI hysteresis & reliability, alert episode grouping, incidents & PDF, responders, analytics & exports).
- **Frontend Build (`cd frontend && npm run build`):** `tsc -b && vite build` succeeded in `1.93s`.
- **ATZRI Ablation Experiment (`vision/experiment_ablations.py`):**
  - `Full ATZRI`: Peak `81.1`, Dropout Retention `70.5`, `5` transitions, `0.0225 ms/step`
  - `No Temporal Persistence (wP=0)`: `6` transitions (increased flapping)
  - `Unsmoothed Baseline (alpha=1.0)`: Dropout Retention `54.8`
