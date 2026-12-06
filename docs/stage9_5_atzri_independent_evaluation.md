# Stage 9.5 — ATZRI Independent Evaluation Report

**Command:** `.\.venv\Scripts\python.exe experiments/stage9/run_stage9_5_6.py`  
**Artifact:** `experiments/stage9/stage9_5_6_results.json`

---

## 1. Human-Labelled Pedestrian Video Evaluation (Separate from Synthetic!)
- **`samples/demo_crowd.mp4` (`60` frames, labelled `normal_corridor_movement_low_density`):**
  - `A_Occupancy_Only`: mean `15.31` (max `18.6`, `LOW`, `0` false `HIGH/CRIT`)
  - `D_Vision_Only_ATZRI` & `E_Complete_ATZRI_NominalEnv`: mean `4.80` (max `5.6`, `LOW`, `0` false `HIGH/CRIT`)
- **`samples/crossing_test.mp4` (`80` frames, labelled `opposing_crossing_low_density_not_emergency`):**
  - `A_Occupancy_Only`: mean `9.68` (max `9.9`, `LOW`, `0` false `HIGH/CRIT`)
  - `D_Vision_Only_ATZRI` & `E_Complete_ATZRI_NominalEnv`: mean `3.02` (max `3.1`, `LOW`, `0` false `HIGH/CRIT`)
- **Finding:** On low-density real pedestrian videos, ATZRI avoids false emergencies (`0` false `HIGH`/`CRITICAL` frames) and produces lower baseline noise than occupancy-only scaling.

## 2. Synthetic Hazard Ablation Summary (From Stage 7.6/8.5)
- On synthetic sub-capacity counterflow (`40%` occ, `motion=0.8`, `flow=0.9`), `A_Occupancy_Only` stays `40.0 MODERATE` while `Complete ATZRI` (`59.9 HIGH`) and `Occ+Motion+Flow` (`67.0 HIGH`) detect the hazard.
- **Limitation:** Real-world emergency/stampede videos are not available; ATZRI is **not** claimed to predict real stampedes.
