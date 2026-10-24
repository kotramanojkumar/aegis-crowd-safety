# Data model

The local database is SQLite with WAL enabled. Tables are created idempotently at startup; this prototype does not yet have versioned migrations or a PostgreSQL migration target.

| Table | Stored fields and purpose |
| --- | --- |
| `users` | Username, salt, PBKDF2 password hash, role label, creation time. Only one administrator role is implemented. |
| `cameras` | Server-side RTSP address, encrypted credential blob, mobile device key, latitude/longitude, mapped venue zone and image boundary, group, health status, last frame, FPS, inference latency, skipped samples, source label. Camera source addresses and secrets are redacted from API responses. |
| `zones` | Name/type, approved capacity, configured area, normalized venue-map polygon, per-zone density thresholds, permitted-zone flag. Sample areas are illustrative until surveyed. |
| `snapshots` | Aggregated time-series occupancy, density, inflow/outflow, stagnation, and source label by zone. Demo mode retains at most 6,000 newest samples. |
| `incidents` | Unique ID, category/severity, title/location, linked camera/zone, confidence, response status/assignee/timestamps, source and JSON notes timeline. |
| `audit_log` | UTC time, actor, action, target, and bounded action detail for operator changes. |

Raw video frames and per-frame detections are not persisted. Incident evidence snapshots, response-team dispatch records, sensor readings, venue/event tables, route recommendations, role/permission tables, and retention jobs are not implemented in this first version. Add those with explicit privacy controls and retention rules before a field deployment.
