# Stage 10.1 — Repository & Evidence Audit

**Scope:** Strictly read-only audit of CrowdGuard AI's implemented modules, mathematical formulations, and verified vs unverified research evidence.

---

## 1. Module & Formulation Inventory

| Component | Actual Implementation | Mathematical / Algorithmic Formulation | Evidence Classification |
| :--- | :--- | :--- | :--- |
| **Person Detection** | `vision/pipeline.py:PersonTracker` | YOLOv8n (`person-detector.pt` / `.onnx`), `conf=0.25`, `classes=[0]` | **Experimentally evaluated** (`COCO128` 126 paired imgs: `AP50=0.6360`, `mAP50–95=0.4772`, Counting `MAE=0.5952`, `13.15 FPS` inf-only) |
| **Anonymous Tracking** | `vision/pipeline.py` | Ultralytics `bytetrack.yaml` per-worker instance; camera-scoped integer IDs cleared on `stop()` | **Implemented & Tested** (software); **Not validated** on MOT17/20 (`HOTA/IDF1/MOTA` unmeasured) |
| **Zone & Tripwire Analytics** | `vision/analytics.py:CrowdAnalyticsEngine` | Point-in-polygon occupancy, `density = occ / area_sqm`, oriented segment crossing IN/OUT, dwell tracking | **Implemented & Tested** (`test_atzri_and_motion.py`, `test_stage5_3_crowd_intelligence.py`) |
| **Per-Zone Optical Flow** | `vision/motion.py:PerZoneMotionAnalyzer` | Farneback optical flow (`flow_width=240`), circular mean resultant `r_bar`, `inconsistency = 1 - r_bar`, EMA spike `anomaly` | **Implemented & Tested** (`test_atzri_and_motion.py`) |
| **ATZRI 7+1 Risk Engine** | `vision/atzri.py:ATZRIEngine` | `R_cam = 100*(0.20D + 0.18O + 0.15M + 0.12F + 0.18Z + 0.07E + 0.10P)`; `R_raw = min(100, R_cam + 15*Env*freshness)`; EMA `0.35*clamp(rel,0.15,1)`; 3-pt hysteresis | **Simulated** (6-config synthetic ablation `59.9` vs `40.0`) + **Human-labelled low-density video** (`0` false `HIGH/CRIT`); **Not validated** on real emergencies |
| **Predictive AI** | `vision/predictive_ai.py:PredictiveCongestionEngine` | `horizons=(1,3,5)` min; 5-pt OLS slope + `flow_pressure` + `heuristic_uncertainty_band` | **Experimentally evaluated (Negative Result)**: `MAE 2.295/4.982/8.062` < `10-Step Linear Trend` (`1.966/3.140/5.214`) on 112 untouched test steps |
| **Adaptive Scheduler** | `vision/scheduler.py:AdaptiveCameraScheduler` | `threading.Condition` priority-aware FIFO + `100ms/level` aging, `max_concurrent`, stride 1/2/3, separated skips vs drops | **Tested & Experimentally evaluated** (3-min/level sustained + `n=5` multi-trial CPU runs) |
| **Privacy Architecture** | `vision/pipeline.py` (`FrameRingBuffer(maxlen=60)`), `routes_cameras.py` (`upload` `410 Gone`) | RAM-only frames, zero disk media, aggregate `OccupancySnapshot` only, optional MJPEG face blur | **Implemented & Tested** (static grep + runtime `data/` FS diff `[]` + DB audit) |
| **Multi-Venue RBAC & Dispatch** | `backend/app/rbac.py`, `routes_incidents.py`, `routes_responders.py`, `routes_responder_pwa.py` | 9 default RBAC roles, venue/org isolation, P1–P4 alert scoring, playbooks, `/respond/{token}` & PWA | **Tested** (`113/113` pytest); Web Push (`pywebpush`) **Not implemented** |
| **Density-Map Counting** | — | CSRNet / MCNN / DM-Count | **Not implemented** |

---

## 2. Summary Separation
- **Implemented & Software-Tested:** Full web stack, 9-role RBAC, zero-persistence pipeline, scheduler, ATZRI, playbooks, Responder PWA/tokens (`113/113` pytest, `5/5` Vitest).
- **Experimentally Evaluated (GT / Held-Out):** `COCO128` person detection & counting (`126` paired imgs); `112`-step chronological predictive AI comparison (negative result); `n=5` CPU scalability trials; physical single USB webcam (`14.1 FPS`).
- **Simulated Only:** ATZRI hazard sensitivity ablations (synthetic counterflow/multi-hazard inputs).
- **Not Implemented / Not Validated:** `MOT17` tracking (`HOTA/IDF1/MOTA`), `ShanghaiTech` density-map counting, `CrowdHuman` dense detection, real-world stampede/emergency prediction, PostgreSQL runtime, Web Push delivery.
