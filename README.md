# Aegis Crowd Safety

Aegis is a local crowd-monitoring prototype. Live mode is the default and does not seed demonstration cameras, people, incidents, or venue counts. It supports real USB/webcams attached to the Aegis host, RTSP cameras, and paired mobile browsers. Each feed has its own live people detector and camera-local tracker.

## Camera sources

- **USB/webcam:** Opened by OpenCV on the computer running Aegis. Add a webcam from Camera wall and test its device index. Run Aegis directly on Windows when using a Windows webcam; Docker Desktop does not pass host webcams into this container setup.
- **Phone camera:** Open Camera wall → Connect phone, scan the one-use QR on a phone using the same Wi-Fi/LAN, then allow camera and (optionally) location access. The phone uploads a reduced 640px JPEG frame about twice per second. The server runs the same person tracker and shows the phone beside webcams in the 1/4/9/16 camera grid. GPS locates the phone camera/site, not people in the image.
- **IP/CCTV:** Register an RTSP/RTSPS source. Credentials stay on the Aegis server.

Phone camera and GPS permissions require a trusted HTTPS page. `localhost` is a secure context only on the same device; on a phone, `localhost` means the phone itself. Both devices must be on the same LAN, and Aegis must bind to a LAN interface. A one-use pairing QR expires after five minutes. Frames are held in memory for inference and are not recorded by this prototype.

## Install and run on Windows

Use Python 3.11 or newer. Install the vision and QR dependencies and download the small COCO person-detection model:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-vision.txt
New-Item -ItemType Directory -Force models | Out-Null
Invoke-WebRequest -Uri 'https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11n.pt' -OutFile 'models/person-detector.pt'
```

For a single-computer webcam test, set a fresh administrator and run live mode:

```powershell
$env:AEGIS_MODE = 'live'
$env:AEGIS_ADMIN_USER = 'operator'
$env:AEGIS_ADMIN_PASSWORD = 'change-this-to-a-long-password'
$env:AEGIS_MODEL_PATH = 'models/person-detector.pt'
$env:AEGIS_DB = 'data/aegis-live.sqlite3'
.\.venv\Scripts\python.exe -m app.server
```

Open <http://127.0.0.1:8765>, sign in with those credentials, then add and test the webcam. A new live database starts with no sample venue or cameras. Set `AEGIS_SECRET_KEY` to a Fernet key before saving RTSP credentials.

## Pair phones on the local network

Phones block camera/GPS access on plain HTTP LAN addresses. Create a local HTTPS certificate for the computer's LAN address, trust its public root certificate on the computer and phone, then start Aegis bound to the LAN. From PowerShell in the project folder:

```powershell
$lanIp = (Get-NetIPAddress -InterfaceAlias 'Wi-Fi' -AddressFamily IPv4 -AddressState Preferred | Select-Object -First 1 -ExpandProperty IPAddress)
.\.venv\Scripts\python.exe scripts\setup_local_tls.py $lanIp
certutil -user -addstore Root .\certs\rootCA.cer
$firewallScript = (Resolve-Path .\scripts\enable_phone_firewall.ps1).Path
Start-Process powershell.exe -Verb RunAs -ArgumentList "-NoProfile -ExecutionPolicy Bypass -File `"$firewallScript`" -LanIp $lanIp" -WindowStyle Hidden
$env:AEGIS_MODE = 'live'
$env:AEGIS_HOST = '0.0.0.0'
$env:AEGIS_PORT = '8765'
$env:AEGIS_PUBLIC_URL = "https://${lanIp}:8765"
$env:AEGIS_TLS_CERT = 'certs/aegis.pem'
$env:AEGIS_TLS_KEY = 'certs/aegis-key.pem'
$env:AEGIS_ADMIN_USER = 'operator'
$env:AEGIS_ADMIN_PASSWORD = 'change-this-to-a-long-password'
$env:AEGIS_MODEL_PATH = 'models/person-detector.pt'
$env:AEGIS_DB = 'data/aegis-live.sqlite3'
.\.venv\Scripts\python.exe -m app.server
```

If using Ethernet, replace `Wi-Fi` with the adapter name from `Get-NetIPAddress`. Approve the Windows administrator prompt for the firewall rule. Open `https://<computer-LAN-IP>:8765` on the computer and sign in. In the pairing dialog, download `rootCA.cer`, transfer that public certificate to each phone, and install it as a trusted CA certificate in the phone's security settings. Then generate a fresh QR and scan it; allow camera and location access. The elevated firewall script adds a rule limited to this app, TCP port 8765, this LAN address, and devices on the local subnet. The phone and computer must stay on the same Wi-Fi; guest Wi-Fi client isolation can block them. Never copy or share `certs/rootCA-key.pem`.

## Docker

Docker Compose is for RTSP and phone sources; the current container setup cannot access a Windows host webcam. Create `.env` with strong `AEGIS_ADMIN_USER`, `AEGIS_ADMIN_PASSWORD`, `AEGIS_SECRET_KEY`, `AEGIS_PUBLIC_URL`, then provide TLS files under `certs/` and model weights under `models/`. `docker compose up --build` runs live mode; it does not use demo data. See [deployment notes](docs/deployment.md).

## Current detection limits

People are detected with the configured YOLO COCO model and tracked independently in each camera. Counts can include the same person more than once when views overlap. Zone occupancy and people/m² require a real zone, a calibrated image boundary, and camera placement validation. Phone GPS is the site location and does not locate individual people.

The app can raise a **possible fall-like posture** alert when a tracked person has a wide, low bounding box and little movement for several seconds. This is a coarse visual heuristic, not a trained fall model, a medical diagnosis, or a reliable way to identify medical emergencies. Operators must verify every alert. Fire/smoke recognition, crush prediction, medical diagnosis, cross-camera identity matching, route planning, evacuation orders, and responder notifications are not implemented. Do not rely on this prototype as the sole safety system for an event.

The phone sender samples at about 2 frames/second and the server keeps only the newest inference frame. Four feeds appear in the 4-camera grid; the number of cameras that can run smoothly depends on the computer and detector. Each camera currently loads its own model/tracker, so benchmark CPU/GPU memory and inference latency before increasing camera count.

## Configuration

| Variable | Purpose |
| --- | --- |
| `AEGIS_MODE` | `live` by default; `demo` must be explicitly selected |
| `AEGIS_HOST` / `AEGIS_PORT` | Bind address and port; use `0.0.0.0` for LAN phones |
| `AEGIS_PUBLIC_URL` | HTTPS LAN URL encoded into the pairing QR |
| `AEGIS_TLS_CERT` / `AEGIS_TLS_KEY` | TLS certificate and private key; set both for phone access |
| `AEGIS_ADMIN_USER` / `AEGIS_ADMIN_PASSWORD` | Initial admin account on a new database |
| `AEGIS_DB` | SQLite database path |
| `AEGIS_SECRET_KEY` | Fernet key protecting stored RTSP credentials |
| `AEGIS_MODEL_PATH` | Path to local detector weights |
| `AEGIS_SAMPLE_SECONDS` | Minimum time between detector runs per camera (default `0.5`) |

Generate `AEGIS_SECRET_KEY` with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. Do not commit secrets, TLS private keys, or model weights.

## API and privacy

The standard-library threaded HTTP service serves the UI and JSON API. Live mode excludes seeded demo records from the camera wall, incidents, map, analytics, and counts. Camera video is transported as MJPEG to logged-in dashboard sessions; phone ingest uses a one-use pairing token followed by a temporary per-camera token. Mobile tokens expire after 12 hours or on Stop. Phone frames are decoded in memory and are not stored as video files.

This is a development prototype. A real deployment needs security review, tested authentication and role separation, firewalling, TLS trust management, backups, retention controls, capacity and failover tests, camera calibration, and emergency workflow validation. YOLO11 weights use AGPL-3.0 or Enterprise licensing; review the license before distribution or commercial use.
