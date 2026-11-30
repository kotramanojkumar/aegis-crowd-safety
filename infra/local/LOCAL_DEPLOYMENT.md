# Local Windows Deployment Guide (Mode B)

This guide covers running **Aegis Crowd Safety** completely locally on Windows 10/11 **without internet connectivity** once dependencies and `models/yolox_nano.onnx` are installed.

---

## 1. Quick Start

```powershell
# 1. One-time / idempotent setup (does not overwrite existing local.env)
.\infra\local\install_local.ps1

# 2. Start Backend + Dashboard + Responder PWA
.\infra\local\start_local.ps1

# 3. Stop all local processes
.\infra\local\stop_local.ps1
```

---

## 2. Local URLs & Persistence

- **Operator Dashboard**: `http://127.0.0.1:5173`
- **Responder PWA**: `http://127.0.0.1:5174`
- **Local Backend**: `http://127.0.0.1:8000` (`/health`, `/ready`)
- **Persistent Local DB**: `infra/local/aegis_local.db` (SQLite WAL mode via `SQLiteAegisRepository`)
- **Logs**: `infra/local/logs/` (`backend.*.log`, `dashboard.*.log`, `pwa.*.log`)

---

## 3. Offline Capabilities vs. Connectivity Requirements

- **Works 100% Offline**:
  - Local login & 5-role RBAC
  - Persistent zones, cameras, calibrations, incidents, responders, telemetry counts, and audit logs (`SQLiteAegisRepository`)
  - USB webcam (`USBCameraAdapter` / `CAP_DSHOW`), YOLOX-Nano ONNX inference, ByteTrack, Tripwire, Kalman occupancy, DangerZoneMonitor, PhysicsCongestionDetector
  - Haversine pedestrian dispatch fallback (`1.3 m/s`)
- **Requires Connectivity / Additional Services**:
  - External OpenStreetMap base tiles on Leaflet `VenueMap` (markers & zone polygons still render offline)
  - Cloud sync (`hybrid` mode), live OSRM container, live Web Push (`pywebpush`), and Telegram Bot API

---

## 4. Backup & Recovery

Back up `infra/local/aegis_local.db` while the backend is stopped (or copy via SQLite online backup API).
