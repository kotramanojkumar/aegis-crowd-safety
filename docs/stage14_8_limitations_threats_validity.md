# Stage 14.8 — Limitations and Threats to Validity

**Date:** 2026-12-06

---

## 1. Dataset Limitations
- **No `MOT17` Ground-Truth Tracking Evaluation:** `MOT17.zip` (`5.86 GB`) could not be subset-fetched (`HTTP 404` on individual sequence archives), leaving `MOTA`, `IDF1`, and `HOTA` **`NOT EVALUATED`**.
- **No Dense-Crowd Benchmark Evaluation:** `ShanghaiTech` / `UCF-QNRF` / `CrowdHuman` were not evaluated; `COCO128` (`126` paired images) represents sparse/moderate general scenes, not high-density occlusion.
- **No Independently Validated Hazardous Crowd Footage:** Local sample videos (`demo_crowd.mp4`, `crossing_test.mp4`) contain only benign low-count scenes (`0` positive hazard windows), leaving real-world emergency/stampede recall unvalidated.
- **Small Benign-Video Sample & Single Annotator:** Stage 11.3 covers `9` `1.0 s` windows (`135` frames) annotated by `1` researcher (`Cohen's kappa` not computable).

## 2. Methodological Limitations
- **Synthetic ATZRI Label Coupling:** Stage 11.2's `10` scenarios use shared regime toggles that set both inputs and `gt_hazard` labels (mechanistic ablation only, not independent empirical validation).
- **Predictive Engine Underperformance (Negative Result):** `PredictiveCongestionEngine` underperformed `Persistence` and `10-Step Linear Trend` baselines over `112` steps and is excluded from defended claims.

## 3. Statistical Limitations
- **Small CPU Benchmark Sample (`n=5`):** Yields wider Student-$t$ CIs ($df=4$).
- **Autocorrelated Step Series:** Stage 11.2/11.3 time steps are temporally dependent and cannot support i.i.d. step-level hypothesis tests.

## 4. Hardware & Deployment Limitations
- **Single Hardware Profile & Short Measurement Windows:** Benchmarks reflect one laptop CPU (`Intel Core i7-1360P`, `15.65 GB` RAM, Windows 11) over `5.0 s` intervals and do not generalize to other CPUs, GPUs, or thermal-throttled long runs.
- **No PostgreSQL Runtime or Multi-Camera Field Deployment Validation:** Production tests ran against SQLite WAL and RAM-preloaded/local clips, not a multi-node PostgreSQL deployment or live multi-RTSP venue.

## 5. Privacy & Security Limitations
- **No External Penetration Test or Legal Certification:** Source/FS audits confirm implemented controls, but no third-party red-team audit or formal GDPR/DPDP compliance certification was performed.
