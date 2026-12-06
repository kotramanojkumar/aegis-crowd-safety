# Stage 11.3 — Human-Labelled Crowd-Risk Video Validation

**Date:** 2026-12-06  
**Guidelines:** [stage11_3_annotation_guidelines.md](file:///C:/Users/manoj/Desktop/HACKATHON/docs/stage11_3_annotation_guidelines.md)  
**Script:** [run_stage11_3_video_eval.py](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/run_stage11_3_video_eval.py)  
**Raw Data:** [stage11_3_video_eval.json](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_3_video_eval.json), [stage11_3_video_eval.csv](file:///C:/Users/manoj/Desktop/HACKATHON/experiments/stage11/stage11_3_video_eval.csv)

---

## 1. Annotator Agreement & Dataset Scope

- **Annotators:** `1` (single independent researcher). **Cohen's kappa ($\kappa$) is `NOT APPLICABLE — single annotator`** and cannot be computed.
- **Unique Local Videos Evaluated:** `2` (`samples/demo_crowd.mp4` and `samples/crossing_test.mp4`; `samples/demo.mp4` was excluded as an exact SHA-256 duplicate of `demo_crowd.mp4`).
- **Windows:** `9` non-overlapping `1.0`-second windows (`15` frames/window at `15.0 FPS`), all independently labelled `LOW` (`BENIGN`) prior to pipeline execution.
- **No Leakage:** Unmodified production `PersonTracker` (`models/person-detector.pt`, PyTorch), `PerZoneMotionAnalyzer`, and `ATZRIEngine` (`max_occupancy=15`, `density_limit=3.5`, `area_sqm=25.0`, `normal` zone) were run with zero video-specific threshold tuning.

---

## 2. Aggregate Validation Metrics

| Metric | Measured Value | Notes |
|---|---:|---|
| Total Windows (`1.0 s`) | `9` | `4` (`demo_crowd.mp4`) + `5` (`crossing_test.mp4`) |
| Ground-Truth Hazard Windows | `0` | Both local clips depict calm, low-count pedestrians |
| Ground-Truth Benign Windows | `9` | `LOW` |
| True Negatives (`TN`) | `9` | `100%` of benign windows stayed `LOW` |
| False Positives (`HIGH`/`CRITICAL`) | `0` | `false_high_critical_rate = 0.0000` |
| False Positives (`MODERATE+`) | `0` | `0` false elevations |
| Specificity (`HIGH`/`CRITICAL`) | `1.0000` | `9 / 9` |
| Sensitivity / Recall | `NOT EVALUATED` | `0` positive crowd-hazard windows in local clips |
| Precision / F1 | `NOT EVALUATED` | `0` true positives and `0` false positives |

---

## 3. Per-Window Results

| Video | Window (s) | GT Level | Mean Occ | Max Occ | Unique Track IDs | Mean ATZRI | Max ATZRI | Predicted Max Level |
|---|---|---|---:|---:|---:|---:|---:|---|
| `demo_crowd.mp4` | `0.0–1.0` | `LOW` | `3.13` | `4` | `4` | `5.54` | `6.4` | `LOW` |
| `demo_crowd.mp4` | `1.0–2.0` | `LOW` | `3.07` | `4` | `4` | `5.77` | `6.6` | `LOW` |
| `demo_crowd.mp4` | `2.0–3.0` | `LOW` | `3.00` | `3` | `3` | `5.55` | `5.7` | `LOW` |
| `demo_crowd.mp4` | `3.0–4.0` | `LOW` | `3.00` | `3` | `3` | `5.55` | `5.7` | `LOW` |
| `crossing_test.mp4` | `0.0–1.0` | `LOW` | `2.00` | `2` | `2` | `3.51` | `3.6` | `LOW` |
| `crossing_test.mp4` | `1.0–2.0` | `LOW` | `2.00` | `2` | `2` | `3.60` | `3.6` | `LOW` |
| `crossing_test.mp4` | `2.0–3.0` | `LOW` | `1.93` | `2` | `3` | `3.49` | `3.6` | `LOW` |
| `crossing_test.mp4` | `3.0–4.0` | `LOW` | `2.00` | `2` | `2` | `3.60` | `3.6` | `LOW` |
| `crossing_test.mp4` | `4.0–5.0` | `LOW` | `2.00` | `2` | `2` | `3.60` | `3.6` | `LOW` |

---

## 4. Scientific Interpretation & Limitations

1. **Zero False Alarms on Benign Real/Test Video:** Across `135` evaluated frames (`9` windows), ATZRI scores remained tightly bounded (`3.49–5.77` mean, `6.6` max) with `0` false `MODERATE`, `HIGH`, or `CRITICAL` triggers.
2. **Evidence Gap:** Because no real-world crowd-crush, panic, or high-density hazard video is present in the local workspace, **empirical recall/F1 on real hazardous crowd video remains unverified** (`NOT EVALUATED`).
