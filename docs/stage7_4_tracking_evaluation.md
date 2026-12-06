# Stage 7.4 — Multi-Object Tracking Evaluation Report

**Objective:** Compare the live `ByteTrack` (`bytetrack.yaml`) tracker against `BoT-SORT` (`botsort.yaml`) on identical sample-video inputs while respecting camera-scoped identity boundaries.  
**Command:** `.\.venv\Scripts\python.exe experiments/stage7/run_stage7_3_4_det_track.py`  
**Result Artifacts:** `experiments/stage7/stage7_3_4_results.json`, `experiments/stage7/stage7_3_4_results.csv`

---

## 1. Measured Tracker Comparison (`models/person-detector.pt`, `conf=0.25`)

| Video | Tracker | Frames | FPS | Mean / p95 (ms) | Unique Track IDs | ID Churn Events | RSS Delta (MB) |
| :--- | :--- | :---: | :---: | :--- | :---: | :---: | :---: |
| `demo_crowd.mp4` | **ByteTrack** (`bytetrack.yaml`) | 60 | **19.12** | `52.31 / 83.34` | `4` | `1` | `+164.33` |
| `demo_crowd.mp4` | **BoT-SORT** (`botsort.yaml`) | 60 | `16.39` | `61.00 / 70.82` | `4` | `1` | `+39.61` |
| `crossing_test.mp4` | **ByteTrack** (`bytetrack.yaml`) | 80 | **19.05** | `52.49 / 59.09` | `3` | `1` | `+18.31` |
| `crossing_test.mp4` | **BoT-SORT** (`botsort.yaml`) | 80 | `17.55` | `56.99 / 63.87` | `2` | `0` | `+31.32` |

## 2. Ground-Truth Metrics & Privacy Boundary
- **HOTA, IDF1, MOTA, Ground-Truth ID Switches:** **NOT EVALUATED** (missing MOT17/MOT20 human tracking annotations).
- **Privacy Boundary:** All track IDs are temporary, in-memory, and strictly camera-scoped (`PersonTracker` per worker; no cross-camera re-identification).
