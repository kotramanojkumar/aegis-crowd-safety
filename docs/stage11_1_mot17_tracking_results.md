# Stage 11.1 — MOT17 Tracking Validation Results

**Date:** 2026-12-06  
**Overall Verdict:** **`NOT EVALUATED`**

---

## 1. Summary Table

| Metric | Result | Status / Reason |
|---|---|---|
| MOTA | `NOT EVALUATED` | `MOT17.zip` is `5,860,214,001` bytes (`5.86 GB`); individual sequence ZIPs return `HTTP 404` |
| IDF1 | `NOT EVALUATED` | Same as above; `motmetrics` and `scipy` are not installed in `.venv` |
| HOTA | `NOT EVALUATED` | Same as above |
| ID Switches (`IDSW`) | `NOT EVALUATED` | Same as above |
| Track Fragmentations (`FM`) | `NOT EVALUATED` | Same as above |

---

## 2. Impact on Research Claims

- **Anonymous Tracking Stability:** ByteTrack anonymous camera-scoped ID assignment is verified at the functional/unit-test level (`tests/backend`, `tests/test_system.py`), and sample-video operational behaviour is tested in Stage 11.3, **but quantitative MOTA / IDF1 / ID-switch tracking accuracy on a standard pedestrian tracking benchmark remains unverified**.
- **Required Future Work:** To complete MOT17 evaluation without changing production code, run `TrackEval` on an offline-mounted MOT17 training split (`MOT17-02`, `MOT17-04`, `MOT17-09`) with `person-detector.pt` + ByteTrack (`conf=0.25`, `classes=[0]`).
