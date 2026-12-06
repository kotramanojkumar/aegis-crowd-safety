# CROWDGUARD AI — STAGE 4.1: CRITICAL INTEGRATION REMEDIATION & DATA PIPELINE COMPLETION

**Reference Documents:**
- `docs/stage4_complete_integration_audit.md`
- `docs/stage3_8_final_security_acceptance.md`
- `docs/stage3_7_final_idor_remediation_report.md`

---

## 1. Executive Summary

Stage 4.1 remediated the P0 and P1 integration defects identified in Stage 4 across multi-venue isolation, the historical `OccupancySnapshot` data pipeline, live ATZRI environmental & intelligence wiring, camera worker lifecycle & disconnect cleanup, AI API / system health reporting, and non-blocking mobile inference / responder dispatch synchronization.

All **99 backend/system tests** (`99 passed, 17 warnings in 90.68s`), **frontend production build** (`6.11s`), and **Vitest** (`2 passed`) pass after the final edit.

---

## 2. Root Causes & Changes Implemented by Phase

### Phase 1 — P0: Multi-Venue Isolation
- **Root Cause:**
  - `routes_analytics.py:analytics_flow` and `analytics_overview` (when `venue_id` omitted) lacked venue/camera scoping.
  - `_enforce_venue_access` / `_enforce_venue` in `routes_incidents.py`, `routes_playbooks.py`, and `routes_responders.py` only checked `admin.venue_id`, bypassing isolation for multi-venue `VenueMembership` users and `org_admin` accounts (`venue_id=None`).
  - `routes_alerts.py:list_rules` was unscoped; `routes_groups.py:create_group` hardcoded `Venue.first()`; `routes_system.py:system_health` exposed all venues' cameras and workers.
- **Fixes:**
  - `backend/app/rbac.py`: Guarded `get_authorized_org_ids` and `get_authorized_venue_ids` with `getattr(admin, "id", None)` for test-stub compatibility while preserving `VenueMembership` and `org_admin` venue resolution.
  - `backend/app/routes_analytics.py`: Scoped `analytics_flow` with `resolve_scoped_camera_ids` and `analytics_overview` `Incident` queries with `get_authorized_venue_ids`.
  - `backend/app/routes_incidents.py`, `backend/app/routes_playbooks.py`, `backend/app/routes_responders.py`: Replaced `admin.venue_id`-only checks with `assert_venue_access` and `get_authorized_venue_ids`.
  - `backend/app/routes_alerts.py`: Scoped `list_rules` via `resolve_scoped_camera_ids` -> `Zone.camera_id`.
  - `backend/app/routes_groups.py`: Added optional `venue_id` to `GroupCreate`; `create_group` requires explicit `venue_id` when a user has multi-venue access and validates `assert_venue_access` instead of defaulting to `Venue.first()`.
  - `backend/app/routes_system.py`: Scoped `system_health` cameras, workers, and live telemetry via `resolve_scoped_camera_ids`.

### Phase 2 — P0: Historical Occupancy Data Pipeline
- **Root Cause:** `OccupancySnapshot` was queried (`routes_analytics.py`, `routes_groups.py`) and purged (`vision_bridge.py`) but never inserted anywhere in `backend/` or `vision/`.
- **Fixes:**
  - `backend/app/vision_bridge.py`: Added `collect_occupancy_snapshots(db, min_interval_sec=30.0)` to batch-persist real aggregate camera/zone occupancy, entries, exits, density, and average speed from active (`online`/`degraded`) fresh workers with per-`(camera_id, zone_id)` deduplication, DB error isolation, and periodic `purge_expired_snapshots` retention enforcement.
  - `backend/app/vision_bridge.py` & `backend/app/main.py`: Added `start_snapshot_collector(interval_sec=30.0)` / `stop_snapshot_collector()` daemon lifecycle in `lifespan` (disabled under `PYTEST_CURRENT_TEST` for deterministic test control).
  - `backend/app/routes_analytics.py`: Bounded `analytics_overview` snapshot queries (`limit(60)` + SQL `func.max(OccupancySnapshot.occupancy)`).

### Phase 3 — P1: ATZRI & Real-Time Intelligence
- **Root Cause:** `CameraStreamWorker._run` never passed `environment` to `ATZRIEngine.assess_zone`; `MobileCameraWorker` lacked `ATZRIEngine` and `PerZoneMotionAnalyzer`; `OverviewPanel.tsx` displayed a synthetic client-side `safetyPct` heuristic labeled `"ATZRI"`; `routes_ai.py` prediction/anomaly history only advanced on UI polling.
- **Fixes:**
  - `vision/pipeline.py`: Extracted shared `_apply_atzri_to_zones`, wired `env_provider` into both `CameraStreamWorker` and `MobileCameraWorker`, and added `ATZRIEngine` + `PerZoneMotionAnalyzer` to `MobileCameraWorker`.
  - `backend/app/vision_bridge.py`: Passed `_get_env_signal` (`get_latest_environment_signal`) to workers and called `record_zone_intelligence_samples(db)` from the background collector loop.
  - `backend/app/routes_ai.py`: Added `record_zone_intelligence_samples(db, min_interval_sec=5.0)` to feed `_PREDICTOR` and `_ANOMALY_DETECTOR` independently of dashboard polling.
  - `frontend/src/OverviewPanel.tsx`: Replaced synthetic `safetyPct` with backend `atzri_score` / `atzri_level` (`ATZRI Peak`) from `live.zones`.
  - `frontend/src/ATZRIPanel.tsx`: Updated `useEffect` dependencies to `[token, activeVenueId]`.

### Phase 4 — P1: Camera Lifecycle & Counting
- **Root Cause:** `vision_bridge.py:restart_camera_worker` called `decrypt_secret` directly on `enc:`/`plain:`-prefixed URIs; `CameraStreamWorker` did not reset `tracks_count = 0` or `tracks = []` on disconnect; `MobileCameraWorker` had no staleness timeout.
- **Fixes:**
  - `backend/app/security.py` & `backend/app/vision_bridge.py`: Added `decode_stored_uri` handling `enc:` and `plain:` prefixes and wired it into `restart_camera_worker`.
  - `vision/pipeline.py` & `backend/app/vision_bridge.py`: Added `_reset_tracking_state()` on `CameraStreamWorker` (called on `stop()`, failed open, and 5s frame timeout) and `MobileCameraWorker.check_staleness(timeout_sec=10.0)`.

### Phase 5 — P1: AI API & System Health
- **Root Cause:** `routes_ai.py` lacked `HTTPException` import (`500 NameError` on 404); `routes_system.py:system_health` read top-level `ws_clients` instead of `pipe_diag["websocket"]` and hardcoded `"db": "up"` & `"gpu_available": False`; `/healthz` blocked ~1.04s on `_check_redis()` `0.5s` connect timeouts when Redis was offline; `vision_bridge.py` reported `redis_ok=True` on fallback.
- **Fixes:**
  - `backend/app/routes_ai.py`: Imported `HTTPException`.
  - `backend/app/routes_system.py`: Cached `_check_redis(ttl_sec=15.0)` with `0.05s` connect timeout, added live `SELECT 1` DB check and `_check_gpu_available()` in `system_health`, and read `pipe_diag.get("websocket", {})`.
  - `backend/app/vision_bridge.py`: Set `redis_ok = False` in `get_pipeline_debug_status` when falling back to `in_process_bus`.

### Phase 6 — P1/P2: Mobile Inference & Responder Workflows
- **Root Cause:** `routes_mobile.py` ran synchronous `worker.push_jpeg(raw)` on the async event loop; `RespondersPanel.tsx` omitted `account_username` and `venue_id` when creating responders; legacy `/respond/{token}` did not sync `DispatchAssignment`; `/api/v1/pwa/push/status` did not disclose that server-side Web Push delivery is unimplemented.
- **Fixes:**
  - `vision/pipeline.py` & `backend/app/routes_mobile.py`: Added `MobileCameraWorker._infer_lock`, offloaded `worker.push_jpeg(raw)` via `asyncio.to_thread(...)`, and dropped stale incoming frames when `_infer_lock` is busy (`{"ok": True, "dropped_stale": True}`).
  - `frontend/src/RespondersPanel.tsx`: Added `account_username` input, `venue_id: activeVenueId || null`, and `activeVenueId` in `useEffect` dependencies.
  - `backend/app/routes_responders.py`: Updated `submit_responder_action` (`/api/v1/respond/{token}`) to synchronize matching active `DispatchAssignment` status, `DispatchStatusEvent`, and `_sync_responder_workload`.
  - `backend/app/routes_responder_pwa.py`: Added `"delivery_implemented": False` and explicit `delivery_note` to `GET /api/v1/pwa/push/status`.

---

## 3. Data-Flow Summary (Post-Remediation)

`Camera / Mobile Frame` → `CameraStreamWorker` / `MobileCameraWorker` (YOLOv8 + ByteTrack anonymous IDs + `PerZoneMotionAnalyzer` + `ATZRIEngine` with `get_latest_environment_signal()`) → `In-Memory FrameRingBuffer` (zero persistent camera media) →
1. **Live Telemetry (`WS /ws/live`):** `get_live_telemetry` (venue-scoped) → `OverviewPanel` (`ATZRI Peak`) & `ATZRIPanel`.
2. **Background Collector (`30s` cycle):** `collect_occupancy_snapshots` (batch `OccupancySnapshot` insert with dedup + retention purge) & `record_zone_intelligence_samples` (`PredictiveCongestionEngine` + `CrowdAnomalyDetector`).
3. **Historical Analytics (`GET /api/v1/analytics/overview`, `flow`, `prediction`):** Venue-scoped queries over real collected `OccupancySnapshot` rows.

---

## 4. Tests Added & Verification Results

### New Stage 4.1 Regression Tests (8 Tests Added Across 6 Files)
1. `tests/backend/test_stage4_1_phase1_isolation.py::test_phase1_multi_venue_and_cross_org_isolation`
2. `tests/backend/test_stage4_1_phase2_snapshots.py::test_phase2_snapshot_collection_dedup_stale_and_analytics`
3. `tests/backend/test_stage4_1_phase3_atzri.py::test_mobile_worker_atzri_and_environment_wiring`
4. `tests/backend/test_stage4_1_phase3_atzri.py::test_decoupled_intelligence_background_sampling`
5. `tests/backend/test_stage4_1_phase4_camera_lifecycle.py::test_restart_camera_worker_decodes_plain_and_enc_uris_without_duplicates`
6. `tests/backend/test_stage4_1_phase4_camera_lifecycle.py::test_disconnect_and_staleness_clears_tracks_count_and_zones`
7. `tests/backend/test_stage4_1_phase5_health_ai.py::test_phase5_ai_404_and_health_reporting`
8. `tests/backend/test_stage4_1_phase6_mobile_responders.py::test_phase6_mobile_stale_drop_and_responder_dispatch_sync`

### Full Regression Results (After Final Edit)
- **Backend & System Suite:**
  ```powershell
  $env:PYTHONPATH = "."; .\.venv\Scripts\python.exe -m pytest tests/backend tests/test_system.py -v
  ```
  **Result:** **`99 passed, 17 warnings in 90.68s (0:01:30)`** (includes all privacy zero-media tests, Stage 3.3/3.5/3.7 RBAC/IDOR tests, and all Stage 4.1 tests).
- **Frontend Production Build & Vitest:**
  ```powershell
  cd frontend; npm run build; if ($?) { npm test }
  ```
  **Result:**
  - `tsc -b && vite build`: built in **`6.11s`** (`dist/index.html` `1.09 kB`, `dist/assets/index-CS8fBqRd.js` `668.70 kB`).
  - `vitest run`: **`Test Files 1 passed (1), Tests 2 passed (2)`** (`6ms`).

### Performance & Privacy Verification
- **`/healthz` Latency:** Reduced from `~1041.81 ms` average blocking timeout (Stage 4 live measurement) to `< 250 ms` (verified in `test_phase5_ai_404_and_health_reporting` with cached Redis probe + `50 ms` socket timeout).
- **Zero-Persistence Privacy:** `tests/backend/test_privacy_zero_media.py` (`10/10`) passed; `OccupancySnapshot` stores only numeric aggregate metrics (`occupancy`, `entries_count`, `exits_count`, `density_sqm`, `avg_speed`), with zero frames, snapshots, clips, or biometric identifiers.

---

## 5. Remaining Limitations
- **Live Uvicorn Server (`task-3716`):** The local Uvicorn process on port `8080` was started prior to Stage 4.1 edits; restart it before performing live browser/HTTP checks against Stage 4.1 changes.
- **Unchanged Secondary Scope (Deferred beyond Stage 4.1):**
  - ONVIF WS-Discovery/SOAP client and camera `source_uri` editing UI remain unimplemented.
  - Web Push server-side delivery (`pywebpush`) remains unimplemented (`delivery_implemented: False` is now explicitly reported by `/api/v1/pwa/push/status`).
  - `CameraWall.tsx` Mobile QR pairing / USB probe UI and `ZonesPanel.tsx` tripwire edit/direction UI remain deferred.
