# Architecture

```text
Browser UI (static HTML/CSS/JS)
  ├─ same-origin JSON API + CSRF-protected session
  ├─ server-sent event overview updates (5 s)
  └─ authenticated MJPEG camera stream

Python threaded HTTP service
  ├─ authentication / validation / audit
  ├─ SQLite store (WAL)
  ├─ configurable venue zones + transparent temporal risk rules
  ├─ incident workflow + CSV report
  ├─ optional RTSP and host-webcam workers
  └─ paired phone frame uploads → per-camera inference workers
       ├─ OpenCV capture + JPEG encode thread
       └─ latest-frame slot → sampled per-camera YOLO/ByteTrack inference
```

The demo is generated only when explicitly configured and is labeled as simulation. Live mode excludes seeded demo records. RTSP and host-webcam feeds require a successful server-side connection; phone feeds use one-use QR pairing and browser camera permissions over trusted HTTPS. RTSP credentials and phone ingest tokens are never placed in the dashboard UI.

The initial build uses Python's standard HTTP server and SQLite so it runs without package installation, Docker, or a GPU. This is a cohesive single-process development architecture, not a multi-service production deployment. OpenCV and Ultralytics are optional adapters installed separately. Each configured camera has an independent capture loop and tracking model; capacity, reconnect behavior, and model licensing must be evaluated on the actual installation.

The live tracker uses camera-local persistent IDs. It does not reconcile IDs between views. Yellow markers are used until a camera image has been calibrated against zone boundaries. Without that calibration, the API intentionally withholds live zone occupancy, crowd density, flow, and risk levels. That guard prevents raw pixel distances or duplicate camera views from being treated as physical measurements.

## Extension seams

- `app/vision.py`: RTSP, USB/webcam, and mobile frame capture plus detector/tracker adapter.
- `app/risk.py`: explainable per-zone temporal score; thresholds come from zone configuration.
- `app/store.py`: SQLite tables and seed data; replace with migrations and PostgreSQL for multi-worker deployments.
- `app/server.py`: same-origin API handlers, session checks, audit, event stream, and service entry point.
- `web/`: dashboard, map, camera wall, incidents, analytics, configuration, and health views.

Fire/smoke, thermal/environment sensors, validated fall/pose models, medical diagnosis, evacuation routing, public address, lost-person assistance, external notification gateways, and role-specific authorization are not connected. The current possible-fall cue is a coarse bounding-box heuristic only. These capabilities need validated models, authenticated adapters, and safety review rather than simulated enabled controls.
