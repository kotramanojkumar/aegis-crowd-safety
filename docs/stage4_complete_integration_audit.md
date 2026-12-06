# CROWDGUARD AI — STAGE 4: COMPLETE BACKEND, FRONTEND & END-TO-END INTEGRATION AUDIT

**Audit Mode:** Read-Only End-to-End Integration Audit (No application source edits, no DB mutations, no deletions, no deploy/commit/push)  
**Test & Runtime Baselines Used:**
- Backend & System Suite (`pytest tests/backend tests/test_system.py -v`): `91 passed, 17 warnings in 101.66s`
- Frontend Build (`tsc -b && vite build`): passed in `4.31s`
- Frontend Vitest (`vitest run`): `2 passed` (`3ms`)
- Live Uvicorn Process (`task-3716`, PID `21596` on `http://127.0.0.1:8080`): HTTP latency & process resource measurements

---

## MODULE 1 — CAMERA MANAGEMENT

### 1. Frontend Components
- `frontend/src/CameraWall.tsx`: `CameraWall` (L35–455), `CameraItem` (L4–19), `handleAdd` (L135–164), `handleDelete` (L166–174), registration form (L192–255).
- `frontend/src/GroupsPanel.tsx`: `assignCameraGroup` (L140–148) calls `PATCH /api/v1/cameras/{camId}` for group assignment.
- `frontend/src/SystemHealthPanel.tsx`: `restartWorker` (L76–87) calls `POST /api/v1/workers/{cameraId}/restart`.
- `frontend/src/PhoneConnect.tsx`: `PhoneConnect` (L4–308), `startCameraStream` (L37–50), `openIngestWebSocket` (L52–70), `connectAndStream` (L72–178), `stopStreaming` (L180–218), `flipCamera` (L220–226) for `/connect?token=...`.
- `frontend/src/DebugPage.tsx`: `DebugPage` (L21–182) displays `usb_camera` and `pairing_diagnostics`.

### 2. Backend Endpoints
- `backend/app/routes_cameras.py`: `GET /api/v1/cameras/devices` (`list_usb_devices`, L106–112), `GET /api/v1/cameras` (`list_cameras`, L115–128), `POST /api/v1/cameras` (`create_camera`, L131–172), `PATCH /api/v1/cameras/{camera_id}` (`update_camera`, L175–208), `DELETE /api/v1/cameras/{camera_id}` (`delete_camera`, L211–233), `POST /api/v1/cameras/upload` (`upload_video_file`, L236–247, returns `410 Gone`), `POST /api/v1/cameras/{camera_id}/test` (`test_and_start_camera`, L250–295), `GET /api/v1/cameras/{camera_id}/stream` (`stream_camera`, L298–329).
- `backend/app/routes_mobile.py`: `POST /api/v1/mobile/pair` (L59–93), `GET /api/v1/mobile/pair-status` (L96–111), `POST /api/v1/mobile/connect` (L114–157), `POST /api/v1/mobile/{camera_id}/diagnostics` (L173–184), `POST /api/v1/mobile/{camera_id}/telemetry` (L187–206), `POST /api/v1/mobile/{camera_id}/frame` (L209–233), `WS /ws/mobile/{camera_id}/ingest` (L236–265), `POST /api/v1/mobile/{camera_id}/disconnect` (L268–280), `POST /api/v1/mobile/{camera_id}/revoke` (L283–304).
- `backend/app/routes_system.py`: `POST /api/v1/workers/{camera_id}/restart` (`controlled_worker_restart`, L125–147).

### 3. Services & Database Dependencies
- ORM Models (`backend/app/models.py`): `Camera` (L97–120), `MobilePairing` (L123–132), `CameraGroup` (L83–94), `AuditLog` (L53–63).
- Worker lifecycle (`backend/app/vision_bridge.py`): `start_camera_worker` (L299–330), `start_mobile_worker` (L401–416), `stop_camera_worker` (L419–423), `restart_camera_worker` (L426–438), `ensure_demo_camera_running` (L65–111), `get_worker_health_list` (L125–145).
- Capture & probing (`vision/pipeline.py`): `probe_usb_devices` (L234–263), `open_capture` (L266–290), `test_source_connection` (L300–361), `CameraStreamWorker` (L364–602), `MobileCameraWorker` (L605–711).
- Crypto (`backend/app/security.py`): `encrypt_secret` (L119–125), `decrypt_secret` (L128–137).

### 4. Actual Workflow
1. **Standard Camera**: `CameraWall.tsx:handleAdd` → `POST /api/v1/cameras` → `_encode_uri` (`enc:` via Fernet if `CS_ENCRYPTION_KEY` set, else `plain:` unless credentials present) → DB `Camera` insert → (outside pytest, non-mobile) `test_source_connection` + `start_camera_worker` → `CameraStreamWorker._run` opens `cv2.VideoCapture` → `_serialize_camera` returns redacted URI + live worker metrics → `CameraWall` polls `GET /api/v1/cameras` every 3s.
2. **Mobile Pairing**: Admin generates QR via `POST /api/v1/mobile/pair` → phone opens `/connect?token=...` (`PhoneConnect.tsx`) → `GET /api/v1/mobile/pair-status` → `POST /api/v1/mobile/connect` (single-use pair token, creates `Camera(source_type="mobile")`, starts `MobileCameraWorker`, issues `mobile_ingest` JWT) → `WS /ws/mobile/{id}/ingest?token=...` streams JPEG blobs.

### 5. Verified Functionality
- Camera CRUD, credential redaction (`***:***@`), `PATCH` metadata update, `DELETE` + worker stop (`tests/backend/test_cameras_and_vision.py:50–78`).
- File source probe (`POST /api/v1/cameras/{id}/test`) and MJPEG stream output (`tests/backend/test_cameras_and_vision.py:81–113`).
- Upload endpoint returns `410 Gone` (`tests/backend/test_cameras_and_vision.py:116–124`).
- USB device probe (`GET /api/v1/cameras/devices`, monkeypatched, `tests/backend/test_part1_sources.py:41–55`).
- Mobile QR pairing, single-use token enforcement, GPS telemetry, JPEG frame ingest (HTTP & WS), diagnostics, and revocation (`tests/backend/test_mobile_pairing.py:40–97`, `tests/backend/test_part1_sources.py:58–87`).
- **Unverified Live:** Physical RTSP/ONVIF hardware camera connection was not tested against real hardware in this audit.

### 6. Incomplete Functionality
- **ONVIF Integration**: `CameraCreate` (`routes_cameras.py:32`) and `docs/api.md:124` list `"onvif"`, but `vision/pipeline.py:open_capture` (L290) has no WS-Discovery or SOAP `GetStreamUri` client; it passes `source_uri` raw to `cv2.VideoCapture`.
- **Camera Editing**: `CameraUpdate` (`routes_cameras.py:40–45`) cannot update `source_uri` or `source_type`, and `CameraWall.tsx` has no camera edit UI.
- **Standalone Worker Start/Stop**: Only `restart_camera_worker` is exposed (`POST /api/v1/workers/{camera_id}/restart`).

### 7. Integration Gaps
- **Broken `restart_camera_worker` (`backend/app/vision_bridge.py:436`)**: Calls `decrypt_secret(cam.source_uri_enc)` directly without stripping/handling the `"enc:"` / `"plain:"` prefix written by `routes_cameras.py:_encode_uri` (L59–69). Any non-mobile camera restart from `SystemHealthPanel.tsx:78` fails with HTTP 500 (`Failed to decrypt stored secret` or `CS_ENCRYPTION_KEY is not configured`).
- **Missing Mobile Pairing & Revocation UI**: `POST /api/v1/mobile/pair` and `POST /api/v1/mobile/{id}/revoke` are never called anywhere in `frontend/src/`.
- **Missing USB Probe & Connection Test UI**: `GET /api/v1/cameras/devices` and `POST /api/v1/cameras/{id}/test` are never called in `frontend/src/`.
- **Contract Mismatch (`source_type`)**: `docs/api.md:124` omits `"http"` (`rtsp | onvif | webcam | file | mobile`), whereas `routes_cameras.py:32` includes `"http"`; `CameraWall.tsx` bundles `"RTSP / ONVIF Stream"` under `"rtsp"` and lacks `"onvif"`/`"mobile"` options.
- **`MobileCameraWorker` Staleness**: `MobileCameraWorker` (`vision/pipeline.py:605–711`) never marks itself `offline` if the phone drops without calling `/disconnect`.

### 8. Performance Concerns
- `POST /api/v1/cameras` (`routes_cameras.py:154`) runs `test_source_connection` synchronously in the request handler, blocking the FastAPI worker on unreachable RTSP/HTTP streams.
- `probe_usb_devices(9)` (`vision/pipeline.py:234–263`) probes indices `0..9` sequentially across 3 Windows backends (`dshow`, `msmf`, `default`).

### 9. Severity
**High**

### 10. Recommended Corrections
1. Replace `decrypt_secret(cam.source_uri_enc)` in `backend/app/vision_bridge.py:436` with `_decode_uri` (supporting `enc:` and `plain:`).
2. Add Mobile QR Pairing (`POST /api/v1/mobile/pair`) and Revoke (`POST /api/v1/mobile/{id}/revoke`) UI in `CameraWall.tsx`.
3. Wire `GET /api/v1/cameras/devices` and `POST /api/v1/cameras/{id}/test` into `CameraWall.tsx`.
4. Add a frame staleness timeout in `MobileCameraWorker` to mark `offline` and clear counts.
5. Make `test_source_connection` in `POST /api/v1/cameras` non-blocking/backgrounded and align `docs/api.md` `source_type` enum.

---

## MODULE 2 — LIVE MONITORING

### 1. Frontend Components
- `frontend/src/App.tsx`: WebSocket `/ws/live` (`useEffect` L182–225), `refreshLiveTelemetry` (L166–180), `wsStatus` & `lastLiveAt` (L103–104).
- `frontend/src/CameraWall.tsx`: Grid selector (`1x1`, `2x2`, `3x3`, fullscreen, L37–38, L275–303), overlay toggles (`showBoxes`, `blurFaces`, L39–40, L324–336), MJPEG `<img>` stream (L385–390), 3s polling loop (L127–133).
- `frontend/src/OverviewPanel.tsx`, `frontend/src/GroupsPanel.tsx` (L216), `frontend/src/ZonesPanel.tsx` (L322).

### 2. Backend Endpoints
- `backend/app/routes_ws.py`: `GET /api/v1/analytics/live` (L25–33), `GET /api/v1/debug/pipeline` (L36–42), `WS /ws/live` (L45–125), `WS /ws/debug` (L128–193).
- `backend/app/routes_cameras.py`: `GET /api/v1/cameras/{camera_id}/stream` (L298–329).

### 3. Services & Database Dependencies
- `backend/app/vision_bridge.py`: `get_live_telemetry` (L454–568), `mjpeg_frames` (L571–583), `record_ws_client` (L51–53), `record_ws_push` (L56–62).
- `vision/media_buffer.py`: `FrameRingBuffer` (L11–39; `snapshot_and_clip` is a privacy no-op returning `("", "")`).
- `vision/pipeline.py`: `draw_overlays` (L157–217), `CameraStreamWorker.get_jpeg` (L425–447), `MobileCameraWorker.get_jpeg` (L693–711).

### 4. Actual Workflow
1. `App.tsx` opens `WS /ws/live?token=...&venue_id=...` → `websocket_live` validates JWT and pushes `telemetry.update` every 1.0s → `App.tsx` updates `live` state for `OverviewPanel`, `ZonesPanel`, and `ATZRIPanel`.
2. `CameraWall.tsx` renders `<img src="/api/v1/cameras/{id}/stream?boxes=...&blur_faces=...&token=...">` → `mjpeg_frames` calls `worker.get_jpeg()` (copies `_raw_frame`, optionally applies Gaussian blur on faces, draws polygons/tripwires/boxes + `ID {track_id}`, encodes JPEG Q80).

### 5. Verified Functionality
- `/ws/live` pushes `telemetry.update` (`tests/backend/test_counting_and_density.py:103–106`).
- MJPEG stream returns `multipart/x-mixed-replace` JPEG frames (`tests/backend/test_cameras_and_vision.py:107–111`).
- Zero-persistence camera privacy (`FrameRingBuffer.snapshot_and_clip` returns `("", "")`, no `cv2.imwrite`/`VideoWriter`, `tests/backend/test_privacy_zero_media.py:46–146`).

### 6. Incomplete Functionality
- **No WebSocket Auto-Reconnect (`App.tsx:208–224`)**: `ws.onclose` and `ws.onerror` only set `wsStatus("offline")`; `last_seq` resync supported by `routes_ws.py:50` is never used.
- **MJPEG Stream Error Stuck State (`CameraWall.tsx:385–390`)**: `streamFailed[cam.id] = true` only clears if `c.status === "offline"` in the 3s poll (`L69–71`).
- **Resource Cleanup**: `CameraWall.tsx:86` creates a new `AudioContext` per alert beep; `useEffect` fetch calls in `CameraWall.tsx` and `ZonesPanel.tsx` lack `AbortController`.

### 7. Integration Gaps
- **`CameraWall.tsx` Ignores `/ws/live`**: `App.tsx:754` does not pass `live` to `CameraWall`; `CameraWall` polls `/api/v1/cameras` and `/api/v1/alerts` every 3s.
- **Broken WS Stats in `/api/v1/health` (`routes_system.py:116–120`)**: Reads `pipe_diag.get("ws_clients", 0)` instead of `pipe_diag.get("websocket", {}).get("active_clients", 0)`, always reporting `WS 0 / Idle`.
- **Missing `zones` Query Param on `/stream`**: `routes_cameras.py:stream_camera` hardcodes `show_zones=True` (`L327`) despite `docs/api.md:134` documenting `?zones=1`.
- **JWT in URL Query String**: `App.tsx:208` and `CameraWall.tsx:386` pass bearer tokens in URLs.

### 8. Performance Concerns
- **Unbounded `mjpeg_frames` Loop (`vision_bridge.py:579–583`)**: When `worker.get_jpeg()` returns `None`, `mjpeg_frames` sleeps `0.066s` in `while True` without yielding, so FastAPI cannot detect client disconnect until a frame arrives.
- **Per-Viewer JPEG Re-Encoding**: Each `<img>` tag triggers independent `draw_overlays` + `cv2.imencode` at ~15 FPS.

### 9. Severity
**High**

### 10. Recommended Corrections
1. Add exponential-backoff WS reconnection + `last_seq` resync in `App.tsx:207–225`.
2. Pass `live` telemetry to `CameraWall.tsx` and add stream retry logic for `streamFailed`.
3. Fix `routes_system.py:116–120` to read `pipe_diag.get("websocket", {})`.
4. Add `zones: bool = Query(default=True)` to `stream_camera` (`routes_cameras.py:298`).
5. Make `mjpeg_frames` async with disconnect checks when `get_jpeg()` is `None`.

---

## MODULE 3 — ZONES AND TRIPWIRES

### 1. Frontend Components
- `frontend/src/ZonesPanel.tsx`: `ZonesPanel` (L85–561), `handleCanvasClick` (L130–139), `startEditZone` (L141–156), `saveZone` (L164–228), `addTripwire` (L230–256), `delZone` (L258–265), `delTripwire` (L267–274), SVG canvas (L316–391).

### 2. Backend Endpoints
- `backend/app/routes_zones.py`: `GET/POST /api/v1/zones` (L89–149), `PATCH/DELETE /api/v1/zones/{zone_id}` (L152–205), `GET/POST /api/v1/tripwires` (L208–250), `PATCH/DELETE /api/v1/tripwires/{tripwire_id}` (L253–295).

### 3. Services & Database Dependencies
- ORM Models (`backend/app/models.py`): `Zone` (L135–151, `polygon_norm` JSON), `Tripwire` (L154–164, `line_norm` & `direction_vec` JSON), `AlertRule` (L167–180).
- `backend/app/vision_bridge.py`: `sync_camera_geometry` (L333–378).
- `vision/analytics.py`: `point_in_polygon` (L111–122), `segments_intersect` (L129–139), `CrowdAnalyticsEngine` (L142–418).

### 4. Actual Workflow
`ZonesPanel.tsx` loads camera MJPEG stream and sets `videoRatio` (`naturalWidth / naturalHeight`, L324–328) → user clicks `<svg viewBox="0 0 1 1">` → `saveZone` / `addTripwire` calls `routes_zones.py` → `_validate_polygon_norm` checks `>= 3` vertices in `[0,1]` and Shoelace area `>= 1e-4` → DB commit → `sync_camera_geometry(camera_id, db)` updates worker in-memory → `CrowdAnalyticsEngine` evaluates zones/tripwires per frame.

### 5. Verified Functionality
- Zone/tripwire CRUD, degenerate polygon rejection (`422`), all 9 zone types, and live evaluation (`tests/backend/test_counting_and_density.py:39–133`).
- Cross-camera isolation (`sync_camera_geometry` scopes by `camera_id`, each worker has an isolated `CrowdAnalyticsEngine`).
- Stage 3.7 cross-venue IDOR protection on `PATCH/DELETE /tripwires/{id}` (`tests/backend/test_stage3_7_final_idor.py`).

### 6. Incomplete Functionality
- **No Tripwire Edit UI**: `PATCH /api/v1/tripwires/{id}` exists, but `ZonesPanel.tsx` has no edit flow.
- **Hardcoded Direction Vector**: `ZonesPanel.tsx:242` hardcodes `direction_vec: [0, -1]`.
- **Missing `dwell_limit_sec` UI**: Always uses backend default `60`.
- **Missing `line_norm` Bounds Validation**: `routes_zones.py:226–270` does not validate `[0.0, 1.0]` bounds or non-zero length on `line_norm`.

### 7. Integration Gaps
- **Mobile Camera Tripwire Discard**: `POST /api/v1/tripwires` persists tripwires for `mobile` cameras, but `MobileCameraWorker.update_geometry` (`vision/pipeline.py:652`) silently sets `self._tripwires = []`.
- **Offline Aspect-Ratio Fallback**: When offline, `ZonesPanel.tsx:318` defaults to `"16 / 9"`, risking misalignment on 4:3 or 9:16 portrait feeds.
- **No Auto-Linked `AlertRule`**: Saving a zone in `ZonesPanel.tsx` does not create an `AlertRule`, so backend zone alerts never fire until a rule is separately created in `AlertsPanel.tsx`.

### 8. Performance Concerns
- Low for typical zone counts (<50/camera); `point_in_polygon` and optical flow masks execute per zone per frame.

### 9. Severity
**Medium**

### 10. Recommended Corrections
1. Add tripwire edit, direction-vector selector, and `dwell_limit_sec` inputs in `ZonesPanel.tsx`.
2. Validate `line_norm` bounds `[0.0, 1.0]` and non-zero length in `routes_zones.py`.
3. Disallow or warn on tripwire creation for `mobile` cameras.
4. Offer optional default `AlertRule` creation when saving a zone.

---

## MODULE 4 — CROWD COUNTING AND TRACKING

### 1. Frontend Components
- `frontend/src/CameraWall.tsx` (`Live Count: {cam.tracks_count}`, L392), `OverviewPanel.tsx` (`total_occupancy`, `total_entries`, `total_exits`, L83–102), `ZonesPanel.tsx` (per-zone occupancy/density/flow, L486–556), `DebugPage.tsx` (raw boxes/IDs, L74–79, L173–178).

### 2. Backend Endpoints
- `GET /api/v1/analytics/live` & `WS /ws/live` (`routes_ws.py`), `GET /api/v1/cameras` & `/stream` (`routes_cameras.py`).

### 3. Services & Database Dependencies
- `vision/pipeline.py`: `PersonTracker` (L57–155), `CameraStreamWorker._run` (L449–602), `MobileCameraWorker.push_jpeg` (L656–691).
- `vision/analytics.py`: `CrowdAnalyticsEngine` (L142–418).
- `backend/app/vision_bridge.py`: `get_live_telemetry` (L454–568).

### 4. Actual Workflow
Frame captured → `PersonTracker.detect_and_track(frame)` runs `YOLO.track(..., persist=True, classes=[0], tracker="bytetrack.yaml")` (falling back from `onnx`/`openvino` → `pytorch` → `passthrough`) → normalized foot-center `((x1+x2)/2/w, y2/h)` passed to `CrowdAnalyticsEngine.evaluate` → tripwire crossings (`0.8s` cooldown) + zone occupancy/density/speed/dwell → `get_live_telemetry` sums `tracks_count` across scoped cameras.

### 5. Verified Functionality
- Backend selection & fallback (`tests/backend/test_inference_backends.py:13–66`).
- Occupancy, calibrated density (`occ / area_sqm`), and directional tripwire counting (`tests/backend/test_counting_and_density.py:39–68`).

### 6. Incomplete Functionality
- **Overlapping Camera Double-Counting**: `get_live_telemetry` (`vision_bridge.py:476`) sums `tracks_count` across cameras (`total_occupancy += tracks_count`); intentional privacy trade-off (no cross-camera Re-ID), undocumented in UI.
- **Single-Frame Dwell Reset**: `CrowdAnalyticsEngine.evaluate` (`vision/analytics.py:320–322`) immediately pops `(zone_id, track_id)` from `_zone_enter_ts` on a single missed frame.
- **Unbounded `_crossed_cooldown`**: `analytics.py:155, 196` never prunes expired track keys.
- **Fallback IDs When `boxes.id is None` (`pipeline.py:143–147`)**: `list(range(1, len(xyxy) + 1))` can swap IDs and cause false tripwire crossings.

### 7. Integration Gaps
- **Stale `tracks_count` on Camera Disconnect (`vision/pipeline.py:466–467, 500–505`)**: `CameraStreamWorker._run` sets `status="offline"`, `fps=0.0`, and `self._tracks = []`, **but never resets `self.metrics.tracks_count = 0` or `self.metrics.tracks = []`**. Offline cameras continue reporting their last crowd count indefinitely.
- **MobileCameraWorker Disconnect Staleness**: Same stale count issue when a phone stops streaming without `/disconnect`.

### 8. Performance Concerns
- **Unthrottled Live CPU Loop (`vision/pipeline.py:595–597`)**: Only `source_type == "file"` sleeps (`0.05s`); live `webcam`/`rtsp`/`http`/`onvif` workers run YOLO + optical flow back-to-back with zero sleep.
- **Per-Worker Model Instance**: Each worker loads its own YOLO model instance into RAM (`pipeline.py:381, 620`).
- **Blocking Async Event Loop (`routes_mobile.py:224, 259`)**: `async def` mobile ingest handlers call `worker.push_jpeg(raw)` synchronously on the event loop thread.

### 9. Severity
**High**

### 10. Recommended Corrections
1. Reset `self.metrics.tracks_count = 0`, `self.metrics.tracks = []`, and zone occupancy on disconnect in `CameraStreamWorker._run` (`pipeline.py:466–467, 500–505`) and on timeout in `MobileCameraWorker`.
2. Offload `worker.push_jpeg(raw)` via `await asyncio.to_thread(...)` in `routes_mobile.py:224, 259`.
3. Add configurable frame-rate pacing/throttling in `CameraStreamWorker._run` for live streams.
4. Add a 1–2s grace period before popping `_zone_enter_ts` and prune `_crossed_cooldown` in `vision/analytics.py`.

---

## MODULE 5 — ATZRI RISK INTELLIGENCE

### 1. Frontend Components
- `frontend/src/ATZRIPanel.tsx` (L26–264): Renders per-zone ATZRI v1 (`score`, `level`, `trend`, `C`, `camera_score`, `env_contribution`, `env_status`, 8-cell `atzri_components`, `atzri_reasons`) and polls `/api/v1/ai/zones/intelligence` every 5s for `ATZRI v2`.
- `frontend/src/OverviewPanel.tsx` (L25–438): Computes `highRiskZones` from `live.zones`, but renders a synthetic `safetyPct = Math.max(10, 100 - Math.min(90, activeAlerts * 15 + highRiskZones * 20))` (L95–96) under the `"ATZRI"` label (L310).

### 2. Backend Endpoints
- `GET /api/v1/analytics/live` & `WS /ws/live` (`routes_ws.py`), `GET /api/v1/environment` (`routes_system.py:263–376`), `GET /api/v1/ai/zones/intelligence` (`routes_ai.py:43–124`).

### 3. Services & Database Dependencies
- `vision/atzri.py`: `compute_heat_index_c` (L22–41), `EnvironmentSignal` (L44–100), `ATZRIWeights` (L103–127), `ATZRIAssessment` (L130–147), `ATZRIEngine` (L150–309).
- `vision/motion.py`: `PerZoneMotionAnalyzer.analyze` (L22–99).
- `vision/pipeline.py`: `CameraStreamWorker._run` (L384, L531–564); `MobileCameraWorker` (L605–711) lacks both `ATZRIEngine` and `PerZoneMotionAnalyzer`.
- `vision/predictive_ai.py`: `compute_adaptive_atzri_v2` (L291–324).

### 4. Actual Calculation & Workflow
1. **7 Camera Signals** (`vision/atzri.py:195–207`), normalized to `[0,1]` with weights summing to `1.0`:
   - `D` (Density, `wD=0.20`): `min(1.0, density_sqm / max(0.1, density_limit))` (falls back to `O` if uncalibrated)
   - `O` (Occupancy, `wO=0.18`): `min(1.0, occupancy / max(1, max_occupancy))`
   - `Z` (Zone violation, `wZ=0.18`): `1.0` if `zone_type in ("restricted", "danger") and occupancy > 0` else `0.0`
   - `M` (Movement anomaly, `wM=0.15`): Farneback flow `0.6*(mean_mag/6.0) + 0.4*(spike/3.0)` (`vision/motion.py:86–89`)
   - `F` (Flow inconsistency, `wF=0.12`): `1 - r_bar` of flow vectors `> 0.35 px/frame` (`vision/motion.py:72–80`)
   - `P` (Temporal persistence, `wP=0.10`): fraction of prior smoothed scores `>= 40.0` in `deque(maxlen=15)`
   - `E` (Exit congestion, `wE=0.07`): `min(1.0, O * (0.5 + 0.5 * F))` for `entry_exit`/`emergency` zones
   - `camera_score = 100.0 * (wD*D + wO*O + wM*M + wF*F + wZ*Z + wE*E + wP*P)`
2. **Environmental Contribution** (`vision/atzri.py:67–100, 209–220`): Fuses Rothfusz heat index & apparent temp (`(peak - 27)/15`), US AQI (`(aqi - 50)/200`), and weather code into `0.7*max + 0.3*mean`; applies `0.5` freshness factor if `stale`, additive up to `+15.0` (`env_weight=0.15`). Missing data sets `env_status="missing"`, `env_contribution=0.0`, and appends an explicit reason.
3. **Smoothing, Reliability & Hysteresis** (`vision/atzri.py:162–176, 222–235`): `eff_alpha = 0.35 * clamp(reliability, 0.15, 1.0)`; 3-point hysteresis band (`CRITICAL >=75/<72`, `HIGH >=50/<47`, `MODERATE >=25/<22`, else `LOW`). ATZRI v2 adds up to `+8.0` predictive + `+7.0` anomaly boost (`>=80 CRITICAL, >=60 HIGH, >=35 MODERATE`).
4. **Alert Thresholds**: ATZRI itself does **not** emit alerts (`CrowdAnalyticsEngine.evaluate_rules` handles alerts).

### 5. Verified Functionality
- Signal math, hysteresis, reliability, environmental freshness, and missing-data handling verified by `tests/backend/test_atzri_and_motion.py` and `tests/backend/test_atzri_environment.py`.

### 6. Incomplete Functionality
- **Environment Signal Disconnected in Live Pipeline**: `CameraStreamWorker._run` (`vision/pipeline.py:541–552`) never passes `environment=...` to `self.atzri.assess_zone(...)`. `get_latest_environment_signal()` (`routes_system.py:241`) is never called anywhere, so live `env_contribution` is **always `0.0`** and `env_status` is **always `"missing"`**.
- **Mobile Workers Lack ATZRI & Optical Flow**: `MobileCameraWorker` emits `atzri_score=0.0`, `atzri_level="LOW"`.
- **Unused ATZRI Playbook/Score Fields**: `PLAYBOOKS["atzri_critical"]` (`routes_alerts.py:91–98`) and `Incident.atzri_score` (`models.py:216`) are never triggered/populated automatically.

### 7. Integration Gaps
- `OverviewPanel.tsx:95–96, 310` displays a synthetic `safetyPct` heuristic under the `"ATZRI"` label instead of backend ATZRI scores.
- `ATZRIPanel.tsx:63–73` `useEffect` omits `activeVenueId` and re-fetches on every `total_occupancy` tick.

### 8. Performance Concerns
- `PerZoneMotionAnalyzer.analyze` (`vision/motion.py:48–64`) runs Farneback optical flow every frame and allocates a new mask per zone per frame.

### 9. Severity
**High**

### 10. Recommended Corrections
1. Wire `get_latest_environment_signal()` (with background refresh) into `CameraStreamWorker._run` (`vision/pipeline.py:541`).
2. Add `ATZRIEngine` and `PerZoneMotionAnalyzer` to `MobileCameraWorker`.
3. Replace `OverviewPanel.tsx` `safetyPct` heuristic with real aggregated backend ATZRI score/level.
4. Fix `ATZRIPanel.tsx:73` `useEffect` dependencies (`[token, activeVenueId]`).

---

## MODULE 6 — AI INTELLIGENCE

### 1. Frontend Components
- `frontend/src/ATZRIPanel.tsx`: Renders `/api/v1/ai/models` (L193–216), `/api/v1/ai/zones/intelligence` (L218–261), and anomaly `Confirm`/`Dismiss` via `verifyAnomaly` (L75–91).
- `frontend/src/ZonesPanel.tsx` & `frontend/src/AnalyticsPanel.tsx`.

### 2. Backend Endpoints
- `backend/app/routes_ai.py`: `GET /api/v1/ai/models` (L38–40), `GET /api/v1/ai/zones/intelligence` (L43–124), `POST /api/v1/ai/anomalies/{zone_id}/verify` (L127–151), `GET /api/v1/ai/benchmarks` (L154–162).
- `backend/app/routes_analytics.py`: `GET /api/v1/analytics/prediction` (L88–130), `GET /api/v1/analytics/evacuation` (L133–165).

### 3. Services & Database Dependencies
- `vision/pipeline.py`: `PersonTracker` (YOLOv8 + ByteTrack; `models/person-detector.pt` and `.onnx` present).
- `vision/predictive_ai.py`: `AdvancedDensityEstimator`, `PredictiveCongestionEngine`, `CrowdAnomalyDetector`, `compute_adaptive_atzri_v2`.
- `vision/ai_orchestrator.py`: `ModelRegistry`, `assess_camera_quality`.
- `backend/app/routes_ai.py`: `_PREDICTOR`, `_ANOMALY_DETECTOR`, `_VERIFIED_ANOMALIES` are in-memory singletons (L28–30).

### 4. Actual Workflow & Model Implementation Reality
- **Neural ML**: Only `PersonTracker` (`yolov8-person-baseline`) uses a neural model.
- **Statistical / Rule-Based (No Neural Weights)**: `crowd-density-v2`, `congestion-predictor-v2`, `crowd-anomaly-v1`, and `atzri-adaptive-v2` are pure Python/NumPy math (`runtime="numpy_statistical"`; `ModelRegistry` notes optional CSRNet/DM-Count weights are not bundled).
- **Evacuation Intelligence**: `evacuation_suggestions` (`routes_analytics.py:133–165`) sorts `entry_exit` and `normal` zones by `(density_sqm, occupancy)` ascending — no graph/bottleneck/danger-proximity routing.
- **AI Zone Verification**: Stores decision in `_VERIFIED_ANOMALIES` (in-memory) and writes `AuditLog`; does not feed back into `ATZRIEngine` or `Alert` creation.

### 5. Verified Functionality
- Unit & API tests pass in `tests/backend/test_phase4_ai.py` and `tests/backend/test_crowd_flow.py`.

### 6. Incomplete Functionality
- **`NameError` in `verify_zone_anomaly` (`routes_ai.py:139`)**: Raises `HTTPException(status_code=404, ...)` without importing `HTTPException` (`L7`), causing a `500 NameError` on unknown `zone_id`.
- **Dead `heatmap_4x4`**: `routes_ai.py:69–78` calls `AdvancedDensityEstimator.estimate` without `track_points_norm`, returning all zeros.
- **Missing Quality Signals**: `routes_ai.py:59–62` reads `dropped_frames` and `blur_score` from `get_live_telemetry` `cameras`, which `vision_bridge.py:480–493` never emits (always defaults to `dropped=0, blur=80.0`).
- **Static YOLOv8 Latency**: `ModelRegistry` (`vision/ai_orchestrator.py:119–120`) seeds `mean_latency_ms=48.03, p95_latency_ms=57.54`, never updated by `PersonTracker`.

### 7. Integration Gaps
- **Pull-Driven History**: `_PREDICTOR` and `_ANOMALY_DETECTOR` in `routes_ai.py` only receive `ZoneObservation` when `GET /api/v1/ai/zones/intelligence` is HTTP-polled by `ATZRIPanel.tsx` (every 5s), not from the vision loop.
- **Two Disconnected Prediction Engines**: `AnalyticsPanel.tsx` uses `/api/v1/analytics/prediction` (DB `OccupancySnapshot`, always `0.45` confidence), while `ATZRIPanel.tsx` uses `/api/v1/ai/zones/intelligence`.

### 8. Performance Concerns
- Unbounded in-memory dict growth in `_PREDICTOR`, `_ANOMALY_DETECTOR`, and `_VERIFIED_ANOMALIES` for deleted zones.

### 9. Severity
**High**

### 10. Recommended Corrections
1. Import `HTTPException` in `backend/app/routes_ai.py:7`.
2. Push `ZoneObservation` from a periodic backend collector rather than inside the `GET` handler.
3. Emit `dropped_frames`/`blur_score` in `vision_bridge.py:480–493` and record `PersonTracker` inference latency into `ModelRegistry`.
4. Persist anomaly verifications to DB.

---

## MODULE 7 — ALERTS AND INCIDENTS

### 1. Frontend Components
- `frontend/src/AlertsPanel.tsx` (L32–268), `frontend/src/IncidentsPanel.tsx` (L106–721), `frontend/src/IncidentPlaybookDrawer.tsx` (L62–306), `frontend/src/IncidentDispatchDrawer.tsx` (L18–116), `frontend/src/PlaybooksPanel.tsx` (L76–600).

### 2. Backend Endpoints
- `backend/app/routes_alerts.py`: `/api/v1/rules*` (L133–200), `/api/v1/alerts*` (L215–360).
- `backend/app/routes_incidents.py`: `/api/v1/incidents*` (L227–660, including stats, transitions, ack/assign/escalate/resolve, notes, PDF report).
- `backend/app/routes_playbooks.py`: `/api/v1/playbooks*` (L289–590), `/api/v1/incidents/{id}/recommended-playbook` & `/playbook-executions*` (L596–920).

### 3. Services & Database Dependencies
- `vision/analytics.py:evaluate_rules` (L333–418), `backend/app/vision_bridge.py:_on_vision_alert` (L241–296), `escalate_stale_alerts` (L381–398), `routes_incidents.py:create_or_correlate_incident_from_alert` (L147–224), `backend/app/notifications.py`, `backend/app/audit.py`.

### 4. Actual Workflow
`CrowdAnalyticsEngine.evaluate_rules` (respecting `muted` & `cooldown_sec`) → `_on_vision_alert` deduplicates against `open`/`escalated` `(camera_id, zone_id, alert_type)` → critical or qualifying alerts call `create_or_correlate_incident_from_alert` → `AlertsPanel` polls `/api/v1/alerts` every 4s → operator acks/marks false alarm/converts to incident → `IncidentsPanel` transitions via `VALID_TRANSITIONS` + optimistic locking (`expected_version`) → `IncidentPlaybookDrawer` executes/approves/escalates playbook steps → `notifications.py` sends SMTP/Telegram/Twilio (or `dry_run`/`in_app` fallback).

### 5. Verified Functionality
- Rules CRUD, cooldowns, alert deduplication, incident correlation, optimistic locking (`409`), playbook versioning/approvals, and zero-media privacy (`snapshot_key=""`, `clip_key=""`, `.txt`/`.pdf` attachments only) verified by `test_rules_and_alerts.py`, `test_incidents.py`, and `test_playbooks.py`.

### 6. Incomplete Functionality
- **4 Unimplemented Rule Types**: `RuleCreate` (`routes_alerts.py:27`) accepts `fall`, `fight`, `abandoned_object`, `fire_smoke`, but `evaluate_rules` (`vision/analytics.py:358–413`) only evaluates `overcrowding`, `intrusion`, `dwell`, and `abnormal_motion`.
- **Auto-Incident Type Mismatch**: `vision_bridge.py:278` checks `qualifying_types = {"restricted", "danger", "exit_congestion", ...}`, whereas `evaluate_rules` emits `alert_type="intrusion"` (`vision/analytics.py:384`), so non-critical intrusion alerts never auto-create incidents.
- **Manual Playbook Time Escalation**: `check_time_based_escalations` (`routes_playbooks.py:913`) is never scheduled automatically.

### 7. Integration Gaps
- `IncidentsPanel.tsx:72` `TRANSITIONS.created` omits `"assigned"` (supported by backend `VALID_TRANSITIONS["created"]`).
- `IncidentsPanel.tsx:257–261` sends `upgrade_severity: "critical"` which is ignored by `IncidentEscalate` (`routes_incidents.py:62–65`).
- `trigger_overcrowding_alert` (`routes_alerts.py:279–287`) lacks `assert_camera_access` and falls back to `db.query(Camera).first()` across all venues.
- `list_rules` (`routes_alerts.py:133–142`) returns all `AlertRule` rows across all venues without `resolve_scoped_camera_ids`.

### 8. Performance Concerns
- `escalate_stale_alerts(db)` runs on every 1s `/ws/live` tick inside `get_live_telemetry` (`vision_bridge.py:455`) with N+1 `AlertRule` queries.
- `playbook_analytics` (`routes_playbooks.py:342–345`) runs N+1 queries over `PlaybookExecution`.

### 9. Severity
**Medium**

### 10. Recommended Corrections
1. Remove or implement `fall`/`fight`/`abandoned_object`/`fire_smoke` rule types; align `qualifying_types` in `vision_bridge.py:278` with `"intrusion"`.
2. Scope `list_rules` via `resolve_scoped_camera_ids` and add `assert_camera_access` to `trigger_overcrowding_alert`.
3. Move `escalate_stale_alerts` and `check_time_based_escalations` into a periodic background job.

---

## MODULE 8 — RESPONDER MANAGEMENT

### 1. Frontend Components
- `frontend/src/RespondersPanel.tsx` (L103–629), `IncidentDispatchDrawer.tsx` (L18–116), `ResponderPage.tsx` (`/respond/:token`, L11–110), `ResponderPwaApp.tsx` (`/responder`, L98–736), `frontend/public/sw.js` (L1–73).

### 2. Backend Endpoints
- `backend/app/routes_responders.py`: `/api/v1/responders*`, `/api/v1/incidents/{id}/responder-recommendations`, `/api/v1/dispatches*`, `/api/v1/incidents/{id}/dispatch`, `/api/v1/respond/{token}`.
- `backend/app/routes_responder_pwa.py`: `/api/v1/pwa/me`, `/assignments*`, `/availability`, `/push/*`, `/sync`.

### 3. Services & Database Dependencies
- `backend/app/notifications.py` (`dispatch_to_responder`), `routes_responders.py` (`_sync_responder_workload`, `VALID_DISPATCH_TRANSITIONS`), `routes_responder_pwa.py` (`_resolve_responder_for_account`), DB tables `Responder*`, `Dispatch*`, `ResponderNotification`, `ResponderPushSubscription`.

### 4. Actual Workflow
Admin registers responder (`RespondersPanel`) → recommends & dispatches (`POST /api/v1/dispatches` + legacy `/incidents/{id}/dispatch`) → responder logs into `/responder` PWA (`ResponderPwaApp`) → transitions assignment (`acknowledged` → `accepted` → `en_route` → `on_scene` → `completed`) with `expected_version` → offline actions queue in `localStorage` (`cg_pwa_offline_queue_v1`) and replay via `POST /api/v1/pwa/sync`.

### 5. Verified Functionality
- Responder CRUD, skills/availability/zone check-in, weighted recommendations, dispatch transitions, legacy token links, PWA scoping/IDOR, and `/pwa/sync` conflict handling (`tests/backend/test_responders.py`, `tests/backend/test_responder_pwa.py`).

### 6. Incomplete Functionality
- **Web Push Delivery Never Triggered**: `ResponderPushSubscription` is stored and `sw.js` listens for `push`, but no backend code ever sends a Web Push notification.
- **Offline Playbook Step Updates Not Queued**: `ResponderPwaApp.tsx:284–299` lacks `!navigator.onLine` queueing and `/pwa/sync` rejects `playbook_step`.
- **Offline Read Cache Missing**: `sw.js:30–32` bypasses `/api/` and `ResponderPwaApp` does not cache assignments in `localStorage`/IndexedDB.

### 7. Integration Gaps
- **Missing `account_username` & `venue_id` in `RespondersPanel.tsx:175–184`**: UI-created responders lack `account_username`, preventing `/responder` PWA login unless `email` matches an `AdminAccount.email`.
- **Two Parallel Dispatch Systems**: `RespondersPanel.tsx:244–267` triggers both `DispatchAssignment` and `ResponderDispatch`; acting on `/respond/{token}` does not update `DispatchAssignment.status` or `Responder.active_assignment_count`.

### 8. Performance Concerns
- `dispatch_analytics` (`routes_responders.py:733–736`) and `_serialize_assignment` (`L254–257`) run N+1 queries.

### 9. Severity
**High**

### 10. Recommended Corrections
1. Add `account_username` and `venue_id: activeVenueId || null` to `RespondersPanel.tsx` responder creation.
2. Unify `/respond/{token}` with `DispatchAssignment` and `_sync_responder_workload`.
3. Wire Web Push delivery (e.g., `pywebpush`) or hide the push subscription UI; cache assignments locally in `ResponderPwaApp.tsx` for offline viewing.

---

## MODULE 9 — ANALYTICS AND REPORTING

### 1. Frontend Components
- `frontend/src/AnalyticsPanel.tsx` (L31–196): Fetches `/analytics/overview`, `/analytics/heatmap`, `/analytics/prediction?horizon_min=20`, `/analytics/evacuation`, `/settings`, and triggers `/exports/{csv|pdf}` once on mount (`L63–65`).

### 2. Backend Endpoints
- `backend/app/routes_analytics.py`: `GET /api/v1/analytics/overview` (L21–57), `heatmap` (L60–85), `prediction` (L88–130), `evacuation` (L133–165), `exports/{fmt}` (L168–207), `flow` (L210–242).
- `backend/app/routes_groups.py`: `GET /api/v1/groups/{group_id}/analytics` (L333–352).

### 3. Services & Database Dependencies
- `models.py:OccupancySnapshot` (L288–304), `Incident`, `Camera`, `Zone`; `pdf_report.py:build_text_pdf` (L9–54); `vision_bridge.py:purge_expired_snapshots` (L114–122).

### 4. Actual Workflow
`AnalyticsPanel` mounts → executes 5 `GET` calls once (no polling/WS) → `routes_analytics.py` queries `OccupancySnapshot`, `Incident`, and `get_live_telemetry()` → renders cards, SVG heatmap circles, and bar chart.

### 5. Verified Functionality
- Endpoint schemas and CSV/PDF (`%PDF-1.4`) generation (`tests/backend/test_analytics.py:37–65`, `tests/backend/test_crowd_flow.py:124–132`).

### 6. Incomplete Functionality
- **`OccupancySnapshot` Is Never Inserted**: Nowhere in `backend/` or `vision/` is an `OccupancySnapshot` row ever created (only queried and purged). As a result, `analytics_overview` `series` is always `[]`, `peak_occupancy` falls back to instantaneous occupancy, `analytics_prediction` always returns `confidence=0.45, trend="stable"`, `analytics_flow` `history` is always `[]`, and group analytics `trend` is always `[]`.
- **Incident/Alert Summaries Missing**: `analytics_overview` returns only `total_incidents` count.
- **Incident-Only Exports**: `export_report` exports only `Incident` rows (max 200 CSV / 40 PDF lines).
- **No Auto-Refresh / Freshness Timestamp**: `AnalyticsPanel.tsx` fetches only once on mount.

### 7. Integration Gaps
- **Venue Isolation Leaks in `routes_analytics.py`**:
  - `analytics_flow` (`L210–242`) has no `venue_id` param, calls `get_live_telemetry(db)` unscoped, and queries all `OccupancySnapshot` rows across all venues.
  - `analytics_overview` (`L34–37`) only filters `Incident` `if venue_id:` — omitting `venue_id` leaks all venues' incident counts.
  - `analytics_heatmap` (`L68`) loads all `Camera` rows into memory.
- **Heatmap Stacking**: `analytics_heatmap` plots 1 point per camera using `Camera.map_position` (defaulting to `{0.5, 0.5}`), stacking unpositioned cameras at center.

### 8. Performance Concerns
- `analytics_overview` (`L33`) loads up to 168h of `OccupancySnapshot` rows into Python memory before slicing `[-60:]`.

### 9. Severity
**Critical**

### 10. Recommended Corrections
1. Add a periodic background snapshot writer (every 30–60s) persisting `OccupancySnapshot` rows from active workers.
2. Add `resolve_scoped_camera_ids` to `analytics_flow` and `get_authorized_venue_ids` to `analytics_overview` `Incident` query.
3. Bound `OccupancySnapshot` SQL queries and add auto-refresh + freshness timestamp to `AnalyticsPanel.tsx`.

---

## MODULE 10 — MULTI-VENUE INTEGRATION

### 1. Frontend Components
- `frontend/src/App.tsx`: `activeVenueId` (L110), `POST /api/v1/venues/{nextId}/switch` (L673–694), `WS /ws/live?venue_id=...` (L208), keyed panel remounting (L754–784).
- `frontend/src/OrgsVenuesPanel.tsx` (L51–305) and all venue-aware panels.

### 2. Backend Endpoints
- `backend/app/routes_orgs_venues.py`: `/organizations*`, `/venues*`, `/venues/compare`, `/venues/{id}/switch`, `/rbac/*`, `/users/invite`, `/audit/events`, `/config/effective`.
- `backend/app/rbac.py`: `get_authorized_org_ids`, `get_authorized_venue_ids`, `assert_venue_access`, `resolve_scoped_camera_ids`, `assert_camera_access`, `resolve_effective_config`.

### 3. Services & Database Dependencies
- Scoped via `AdminAccount`, `OrganizationMembership`, `VenueMembership`, `UserRoleAssignment`, `CameraGroup.venue_id`, and `venue_id` columns on `Incident`, `ResponsePlaybook`, `Responder`, `DispatchAssignment`.

### 4. Actual Workflow
Switching venue in `App.tsx` calls `POST /api/v1/venues/{nextId}/switch`, updates `activeVenueId`, reconnects `/ws/live?venue_id=...`, and remounts keyed panels.

### 5. Verified Functionality
- Cross-venue/cross-org isolation for cameras, groups, zones, tripwires, alerts, WebSockets, user management, and single-resource IDORs verified across `test_rbac_multi_venue.py`, `test_stage3_3_security_isolation.py`, `test_stage3_5_rbac_idor.py`, and `test_stage3_7_final_idor.py`.

### 6. Incomplete Functionality & Caveats
- **`_enforce_venue*` Ignores `VenueMembership` & `org_admin` Scope**: `routes_incidents.py:90–93`, `routes_playbooks.py:107–114`, and `routes_responders.py:203–206` only check `admin.venue_id`, bypassing isolation for multi-venue `VenueMembership` users and `org_admin`s with `admin.venue_id=None`.
- **`analytics_flow` & `analytics_overview` Leaks**: Documented in Module 9.
- **`create_camera` (`routes_cameras.py:131–147`) & `create_group` (`routes_groups.py:175–182`)**: `create_camera` does not validate `assert_venue_access` on `body.group_id`; `create_group` attaches new groups to `Venue.first()` instead of an authorized `venue_id`.
- **Frontend Key Gaps**: `OverviewPanel` (`App.tsx:743`) and `OrgsVenuesPanel` (`App.tsx:770`) lack `key` props on venue switch.

### 7. Integration Gaps
- `list_rules` (`routes_alerts.py:133–142`) and `GET/PUT /api/v1/settings` (`routes_system.py:182–235`) operate globally rather than per-venue (`resolve_effective_config`).

### 8. Performance Concerns
- `resolve_scoped_camera_ids` and `get_authorized_venue_ids` query DB on every 1s `/ws/live` loop without using `ScopedTTLCache`.

### 9. Severity
**Critical**

### 10. Recommended Corrections
1. Replace `_enforce_venue*` in `routes_incidents.py`, `routes_playbooks.py`, and `routes_responders.py` with `rbac.assert_venue_access` and `rbac.get_authorized_venue_ids`.
2. Scope `analytics_flow`, `analytics_overview`, `list_rules`, `create_camera`, and `create_group`.
3. Add `key={`ov-${activeVenueId}`}` to `OverviewPanel` in `App.tsx:743`.

---

## MODULE 11 — SYSTEM HEALTH AND OBSERVABILITY

### 1. Frontend Components
- `frontend/src/SystemHealthPanel.tsx` (L37–253), `frontend/src/DebugPage.tsx` (L21–182), `frontend/src/App.tsx` header pill (L666–669).

### 2. Backend Endpoints
- `routes_system.py`: `GET /healthz` (L55–67), `GET /api/v1/health` (L70–122), `POST /api/v1/workers/{id}/restart` (L125–147), `GET /api/v1/audit` (L150–179).
- `routes_ws.py`: `GET /api/v1/debug/pipeline` (L36–42), `WS /ws/debug` (L128–193); `routes_ai.py`: `GET /api/v1/ai/models` (L38–40).

### 3. Services & Database Dependencies
- `observability.py`, `vision_bridge.py` (`get_worker_health_list`, `get_pipeline_debug_status`), `vision/ai_orchestrator.py` (`ModelRegistry`), `cache.py`, `job_queue.py`, `security_hardening.py`.

### 4. Actual Workflow
`CorrelationAndMetricsMiddleware` records request latency and 5xx errors; `SystemHealthPanel` polls `/api/v1/health` every 5s; `DebugPage` streams `/ws/debug` every 1s.

### 5. Verified Functionality
- `/healthz`, `/api/v1/health`, `X-Request-ID`, `api_metrics`, `cache`, `job_queue`, and `/ws/debug` RBAC (`test_auth_and_health.py`, `test_phase5_infra.py`, `test_stage3_3_security_isolation.py`).

### 6. Incomplete Functionality & Static/Fake Indicators
- **Broken WS Stats in `/api/v1/health` (`routes_system.py:116–120`)**: Reads top-level `ws_clients` instead of `pipe_diag["websocket"]`, so `SystemHealthPanel` always shows `WS 0 / Idle`.
- **Hardcoded `"db": "up"` & `"gpu_available": False` (`routes_system.py:108, 121`)**: No live `SELECT 1` or GPU probe in `/api/v1/health`.
- **Seeded Static Model Latencies (`ai_orchestrator.py:119–120`)**: `48.03 ms` / `57.54 ms` hardcoded at startup and never updated; `ai_models` is not rendered in `SystemHealthPanel.tsx`.
- **Redis Always Green in `DebugPage` (`vision_bridge.py:193–204`)**: `redis_ok` stays `True` even when Redis fails and falls back to `in_process_bus`.
- **Stale Header Pill (`App.tsx:188, 668`)**: Fetched once on login/venue switch, never polled.

### 7. Integration Gaps
- `system_health` (`routes_system.py:70`) lacks `system.health.read` permission check and leaks all venues' cameras/workers; `GET /api/v1/audit` (`L150`) is unscoped.

### 8. Performance Concerns
- `/healthz` calls `_check_redis()` (`routes_system.py:48`) with `socket_connect_timeout=0.5`, causing **~1041 ms** blocking latency when Redis is offline (IPv6 + IPv4 connect timeouts).
- `/api/v1/health` runs both `get_live_telemetry(db)` and `get_pipeline_debug_status(db)` (which also pings Redis with `0.3s` timeout) every 5s.

### 9. Severity
**High**

### 10. Recommended Corrections
1. Fix `routes_system.py:116–120` to read `pipe_diag.get("websocket", {})`.
2. Run `SELECT 1` for `"db"` in `/api/v1/health`, check `system.health.read`, and scope `cams`/`workers` via `resolve_scoped_camera_ids`.
3. Cache or bound `_check_redis()` so `/healthz` stays sub-10ms when Redis is disabled/unavailable.
4. Report `redis_ok = False` accurately in `get_pipeline_debug_status` when falling back to `in_process_bus`.

---

## MODULE 12 — PERFORMANCE AND RESOURCE USAGE

### 1. Frontend & Backend Instrumentation
- `backend/app/observability.py`: `CorrelationAndMetricsMiddleware` + `ObservabilityTracker` (p50/p95/p99 HTTP latencies, error rate).
- `vision/pipeline.py`: Per-worker `fps`, `latency_ms` (`Camera.fps`, `Camera.latency_ms`).
- `docs/inference_benchmark_results.json`, `docs/phase4_benchmark_results.json`, `docs/phase5_benchmark_results.json` (served by `GET /api/v1/ai/benchmarks`).

### 2. Backend Endpoints & Services
- `GET /api/v1/health` (`routes_system.py:106–115`), `GET /api/v1/ai/benchmarks` (`routes_ai.py:154–162`).

### 3. Live Measured Runtime Metrics (`http://127.0.0.1:8080`, Uvicorn PID `21596`)
Measured directly during Stage 3.8 / Stage 4 (10 requests per endpoint, no active RTSP cameras):
- **`/healthz` (`200`)**: `min=1030.53 ms`, `avg=1041.81 ms`, `p95=1056.40 ms`, `max=1057.25 ms` (blocked by `_check_redis()` connect timeouts when Redis is not running).
- **`/connect` (`200`)**: `min=5.03 ms`, `avg=17.01 ms`, `p95=31.06 ms`, `max=33.83 ms`.
- **`/api/v1/health` (`401`)**: `min=8.21 ms`, `avg=15.30 ms`, `p95=22.25 ms`, `max=37.68 ms`.
- **`/api/v1/cameras` (`401`)**: `min=8.24 ms`, `avg=21.41 ms`, `p95=32.78 ms`, `max=32.99 ms`.
- **Uvicorn Process (`PID 21596`)**: `WorkingSetMB = 135.68 MB`, `PrivateMemoryMB = 594.00 MB`, `CPU = 4.11 s`.

### 4. Benchmark Measurements vs. Physical Camera Measurements
- **Demo File CPU Inference (`docs/inference_benchmark_results.json`)** — measured on `samples/demo_crowd.mp4` (`45 frames`, `640x360`, `imgsz=640`, Intel 12c/16t CPU, `15.65 GB` RAM):
  - **PyTorch (`models/person-detector.pt`)**: `20.61 FPS`, `48.03 ms` mean latency, `57.54 ms` p95, `57.4%` mean CPU, `433.3 MB` peak RSS (`+157.4 MB` delta).
  - **ONNX (`models/person-detector.onnx`)**: `5.33 FPS`, `166.58 ms` mean latency, `187.10 ms` p95, `57.0%` mean CPU, `528.2 MB` peak RSS.
  - **OpenVINO**: Unavailable (`No module named 'openvino'`).
- **Synthetic / Simulated Benchmarks (NOT physical cameras):**
  - `docs/phase4_benchmark_results.json`: `"scenario_type": "controlled_synthetic_sequence"` (`28 samples`, `0.079 ms` mean pipeline).
  - `docs/phase5_benchmark_results.json`: explicitly notes `"Stream scaling uses simulated camera analytics frames (not physical RTSP cameras)"` (reporting `5064.8`–`6420.3` aggregate FPS across 1–8 simulated streams, API `p50=7.894 ms`, `p95=20.814 ms`).
- **Unverified Live:** Physical multi-camera RTSP/webcam FPS, end-to-end Glass-to-Glass latency, and WebSocket push latency under real multi-camera CPU load were **not** measured with physical cameras in this audit.

### 5. Incomplete Functionality
- No automated frontend rendering FPS / frame-drop telemetry.
- `ModelRegistry` (`yolov8-person-baseline`) does not record live inference latency.

### 6. Integration Gaps
- `GET /api/v1/ai/benchmarks` serves static JSON files from `docs/`, which mix demo-file inference benchmarks with synthetic Phase 4/5 numbers.

### 7. Performance Concerns
- **`/healthz` 1.04s Blocking Latency** when Redis is unavailable.
- **Unthrottled Live `CameraStreamWorker` CPU Loop** + per-worker YOLO model copies.
- **Sync `worker.push_jpeg(raw)`** on async event loop in `routes_mobile.py`.
- **`mjpeg_frames` Spin Loop** when `get_jpeg()` is `None`.
- **`escalate_stale_alerts` N+1 Query** every 1s on `/ws/live`.

### 8. Severity
**High**

### 9. Recommended Corrections
1. Eliminate `/healthz` 1s Redis timeout block (fast-fail or cached probe).
2. Offload mobile JPEG inference with `asyncio.to_thread` and add frame-rate pacing to `CameraStreamWorker`.
3. Move `escalate_stale_alerts` out of `get_live_telemetry` and make `mjpeg_frames` disconnect-aware.

---

## SUMMARY & STAGE 4.1 IMPLEMENTATION PLAN

### Complete Feature Inventory & Verification Matrix

| Feature Area | Verification Status | Implementation Reality |
| :--- | :--- | :--- |
| Camera CRUD, credential redaction, zero-media upload `410` | **Verified** | Real DB + Fernet/plain URI + privacy-enforced `410` |
| Mobile QR pairing, single-use connect, WS/HTTP ingest | **Partially Verified** | Backend/PhoneConnect verified; missing Admin QR/Revoke UI; sync inference blocks event loop |
| ONVIF discovery & camera URI editing | **Unverified / Incomplete** | `onvif` passes raw URI to OpenCV; no URI edit in `PATCH` or UI |
| Live `/ws/live` telemetry & MJPEG overlays/blur | **Partially Verified** | Backend/UI streaming verified; no WS auto-reconnect; `CameraWall` polls 3s; `mjpeg_frames` leak |
| Zones & Tripwires CRUD, normalized polygons, counting | **Partially Verified** | Zone CRUD & counting verified; no tripwire edit/direction UI; mobile discards tripwires |
| YOLOv8 + ByteTrack person tracking | **Verified (demo/test)** | Real `.pt`/`.onnx` models; stale `tracks_count` on disconnect |
| ATZRI v1 & v2 risk scoring | **Partially Verified** | Math verified in tests; live `env_contribution` disconnected (`0.0`); `MobileCameraWorker` lacks ATZRI; `OverviewPanel` uses synthetic `safetyPct` |
| AI Density / Prediction / Anomaly / Evacuation | **Partially Verified** | Statistical/rule-based (`numpy_statistical`); `routes_ai.py` missing `HTTPException` import; pull-driven prediction history |
| Alerts, Incidents, Playbooks & Notifications | **Partially Verified** | Core lifecycle verified; 4 rule types unimplemented; `list_rules` unscoped; `escalate_stale_alerts` N+1 on `/ws/live` |
| Responders & Responder PWA (`/responder`) | **Partially Verified** | Core dispatch/PWA/sync verified; missing `account_username` in UI; Web Push not sent; dual dispatch models |
| Analytics, Historical Trends & Exports | **Partially Verified** | CSV/PDF incident exports work; `OccupancySnapshot` never inserted (trends/predictions empty); `analytics_flow` leaks cross-venue data |
| Multi-Venue & RBAC Isolation | **Partially Verified** | Stage 3.3/3.5/3.7 endpoints verified; `_enforce_venue*` in incidents/playbooks/responders ignores `VenueMembership`; `analytics_flow` & `create_group` unscoped |
| System Health & Observability | **Partially Verified** | Middleware/metrics work; `/api/v1/health` WS stats broken (`0/Idle`), `"db":"up"` hardcoded, `/healthz` takes `~1.04s` without Redis |

### Mock / Simulated / Static Components Identified
1. `OverviewPanel.tsx:95–96, 310`: Client-side `safetyPct` formula labeled `"ATZRI"`.
2. `docs/phase4_benchmark_results.json` & `docs/phase5_benchmark_results.json`: Synthetic/simulated stream benchmarks (not physical RTSP cameras).
3. `vision/ai_orchestrator.py:119–120`: Hardcoded initial YOLOv8 latency (`48.03 ms` / `57.54 ms`), never updated by `PersonTracker`.
4. `routes_system.py:108, 121`: Hardcoded `"db": "up"` and `"gpu_available": False` in `/api/v1/health`.
5. `vision_bridge.py:193–204`: `redis_ok = True` even when Redis is down and falls back to `in_process_bus`.

### Broken Workflows & Critical Integration Gaps
1. **Historical Analytics & Predictions Dead (`OccupancySnapshot` never written)** — `analytics_overview` series, `analytics_prediction`, `analytics_flow` history, and group trends are permanently empty.
2. **Cross-Venue / Multi-Venue Leaks** — `analytics_flow` (`routes_analytics.py:210`) and `analytics_overview` (`L34` when `venue_id` omitted) leak cross-venue data; `_enforce_venue*` in `routes_incidents.py`, `routes_playbooks.py`, and `routes_responders.py` ignores `VenueMembership` & `org_admin` scope; `list_rules` (`routes_alerts.py:133`) is unscoped; `create_group` (`routes_groups.py:175`) hardcodes `Venue.first()`.
3. **Worker Restart Broken for Encoded URIs** — `restart_camera_worker` (`vision_bridge.py:436`) calls `decrypt_secret` directly on `enc:`/`plain:` prefixed URIs.
4. **Live Environment ATZRI Disconnected** — `CameraStreamWorker._run` never passes `environment` into `ATZRIEngine.assess_zone`.
5. **Stale Crowd Counts on Disconnect** — `CameraStreamWorker` (`vision/pipeline.py:466–467, 500–505`) does not reset `tracks_count = 0` when offline.
6. **Missing `HTTPException` Import (`routes_ai.py:139`)** — `verify_zone_anomaly` raises `500 NameError` on 404.
7. **Broken `/api/v1/health` WS Stats (`routes_system.py:116–120`)** & **`/healthz` 1.04s Redis Timeout**.

### Prioritized Stage 4.1 Implementation Plan

#### P0 — Critical Security, Data Integrity & Broken Core Paths
1. **Close Remaining Multi-Venue Leaks**:
   - Replace `_enforce_venue*` in `routes_incidents.py`, `routes_playbooks.py`, and `routes_responders.py` with `rbac.assert_venue_access` / `rbac.get_authorized_venue_ids`.
   - Scope `analytics_flow`, `analytics_overview`, `list_rules`, `trigger_overcrowding_alert`, `create_camera`, `create_group`, and `system_health`.
2. **Fix `restart_camera_worker` URI Decoding (`vision_bridge.py:436`)**: Use `_decode_uri` supporting `enc:`/`plain:`.
3. **Populate `OccupancySnapshot` Periodically**: Add a background snapshot writer (every 30–60s) so historical analytics, 24h peaks, flow history, and `/analytics/prediction` function in production.
4. **Fix `NameError` in `routes_ai.py:139`**: Import `HTTPException`.

#### P1 — High-Impact Functional & Performance Fixes
5. **Reset `tracks_count = 0` & `tracks = []` on Camera Disconnect** (`vision/pipeline.py:466–467, 500–505`) and add disconnect timeout to `MobileCameraWorker`.
6. **Wire Live Environment Signal into `ATZRIEngine`** (`vision/pipeline.py:541`, background refresh of `_env_cache`) and replace `OverviewPanel` synthetic `safetyPct` with real backend ATZRI.
7. **Fix `/api/v1/health` WS Stats & `/healthz` 1s Redis Block** (`routes_system.py:48, 116–120`).
8. **Async Event Loop & Streaming Hardening**: Offload `worker.push_jpeg(raw)` via `asyncio.to_thread` (`routes_mobile.py:224, 259`), add disconnect checks to `mjpeg_frames` (`vision_bridge.py:579`), move `escalate_stale_alerts` out of `get_live_telemetry`, and add WS auto-reconnect in `App.tsx`.
9. **Fix Responder PWA Onboarding Link**: Add `account_username` and `venue_id` to `RespondersPanel.tsx` responder creation, and unify `/respond/{token}` with `DispatchAssignment`.

#### P2 — Medium Functional Completeness & UX Polish
10. Add Mobile QR Pairing / Revoke & USB Probe UI in `CameraWall.tsx`.
11. Add Tripwire edit, direction-vector selector, and `line_norm` `[0,1]` bounds validation (`ZonesPanel.tsx`, `routes_zones.py`).
12. Align `qualifying_types` in `vision_bridge.py:278` with `"intrusion"`, clean up unimplemented alert rule types (`fall`, `fight`, `abandoned_object`, `fire_smoke`), and push AI prediction observations from a background collector instead of `GET /api/v1/ai/zones/intelligence`.
