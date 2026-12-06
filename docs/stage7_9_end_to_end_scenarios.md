# Stage 7.9 — Crowd Scenario & End-to-End Integration Report

**Objective:** Verify end-to-end chains across camera ingestion, live analytics, WebSocket push, multi-venue isolation, incident dispatch, worker restart, and cleanup in an isolated temporary SQLite database.  
**Command:** `.\.venv\Scripts\python.exe experiments/stage7/run_stage7_9_e2e_only.py`  
**Result Artifact:** `experiments/stage7/stage7_9_e2e_results.json`

---

## 1. Scenario Results

| Scenario | Verified Chain | Actual Result | Verdict |
| :--- | :--- | :--- | :---: |
| **Scenario 1: Live Analytics & WS** | `POST /api/v1/cameras` (`201`) -> `GET /api/v1/analytics/live` (`200`) -> `/ws/live` `telemetry.update` | `200 OK`, WS first frame `0.23 ms` | **PASS** |
| **Scenario 2 & 5: Incident Lifecycle** | `POST /api/v1/incidents` (`201`) -> `POST /api/v1/responders` (`201`) -> `POST .../dispatch` (`201`) -> `/transition` (`in_progress` -> `resolved`) | `201 / 200 OK`, `status="resolved"` (`respond/{tok}` tested separately in `test_stage4_1_phase6_mobile_responders.py`) | **PASS** |
| **Scenario 3: Worker Restart & Cleanup** | `POST /api/v1/workers/{id}/restart` (`200`) -> `DELETE /api/v1/cameras/{id}` (`204`) | `200 OK` / `204 No Content` | **PASS** |
| **Scenario 4: Multi-Venue Isolation** | `venue_admin` for Venue 1 queries Venue 2 camera `GET /api/v1/cameras/{c2}` | `404 Not Found` (zero cross-venue leakage) | **PASS** |
