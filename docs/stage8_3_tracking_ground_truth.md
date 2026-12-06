# Stage 8.3 — Ground-Truth Multi-Object Tracking Evaluation

**Status:** **NOT EVALUATED (Missing Ground-Truth Tracking Annotations)**  
- `MOT17.zip` (`5.86 GB`) and `MOT20.zip` (`5.03 GB`) were not downloaded in this session.
- **Unannotated Continuity Proxy (`samples/demo_crowd.mp4` & `crossing_test.mp4`, Stage 7.4):** Live `ByteTrack` (`19.05–19.12 FPS`, `52.3–52.5 ms`, `3–4` unique IDs, `1` ID-churn event) vs `BoT-SORT` (`16.39–17.55 FPS`, `57.0–61.0 ms`, `2–4` unique IDs, `0–1` ID-churn events), strictly camera-scoped with zero cross-camera ID matching.
- **HOTA, IDF1, MOTA, Ground-Truth ID Switches, Track Fragmentation:** Explicitly withheld until `MOT17`/`MOT20` offline evaluation is executed.
