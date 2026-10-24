# Validation plan

The automated checks exercise API and risk-rule behavior only. They do not establish that visual detection is reliable enough for public-safety decisions.

## Run the checks

```powershell
python -m unittest discover -s tests -v
node --check web/app.js
python -m py_compile app/server.py app/store.py app/risk.py app/vision.py
```

## Before a field trial

1. Use authorized footage from each installed camera. Include daylight, night, glare, rain, shadows, occlusions, sparse flow, dense flow, and camera motion.
2. Survey each monitored floor plane. Calibrate the camera, map zone polygons into image coordinates, and verify boundary membership against reviewed annotations. Until this exists, live tracks remain yellow and zone risk stays unavailable.
3. Measure person detection and track precision/recall, count error, ID switches, restricted-boundary false alarms, false negatives, and failure rates per camera and lighting condition. Review crowded-scene cases separately.
4. Validate inflow/outflow and occupancy estimates against independently tallied ground truth. Measure duplicate counts where views overlap. Do not add camera counts across views without a validated de-duplication method.
5. Exercise camera unplug/reconnect, frozen frames, near-black frames, low resolution, network loss, slow inference, model failure, database restart, and browser disconnect. Confirm the feed becomes visibly stale/offline and recovers without replaying an old frame as live. Calibrate the prototype's simple frozen/near-black heuristics to the camera output; they are not a substitute for video quality monitoring.
6. Benchmark the target hardware with the actual camera count, resolutions, codecs, network, and chosen weights. Record p50/p95/p99 camera latency, inference latency, alert latency, FPS, dropped inference samples, CPU, GPU, memory, and bandwidth at steady state and overload.
7. Run a tabletop exercise with venue safety, medical, security, and incident-command staff. Confirm acknowledgement, escalation, radio/public-address approval, accessibility, safe-route review, incident notes, retention, and audit access.
8. Collect operator-confirmed false positives and missed events. Change thresholds only through reviewed venue configuration and repeat the tests.

Do not activate automatic crowd routing, evacuation messaging, medical conclusions, fire alarms, or staffing decisions from this prototype. Such integrations need their own safety review, source authentication, fail-safe behavior, and authorized human approval.
