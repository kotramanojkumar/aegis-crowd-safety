# Camera Setup & Ingest Guide

Aegis Crowd Safety supports four `SourceType` values in [`backend/contracts.py`](./backend/contracts.py): `USB`, `RTSP`, `PHONE`, and `SIMULATED`. All adapters implement the `CameraAdapter` protocol in [`edge/camera_adapters/base.py`](./edge/camera_adapters/base.py) and process frames **strictly in RAM** (`bytes | bytearray`, 0s disk persistence).

> [!WARNING]
> **Unverified Camera Integrations (`NOT VERIFIED`)**:
> Per [`docs/EVALUATION.md`](./docs/EVALUATION.md) and [`docs/KNOWN_LIMITATIONS.md`](./docs/KNOWN_LIMITATIONS.md), the following are **NOT VERIFIED** end-to-end:
> - **Live RTSP / MediaMTX** multi-camera IP stream ingestion (`mediamtx.exe` / `RTSPCameraAdapter`)
> - **Physical phone camera pairing and LAN HTTPS** (`mkcert` TLS end-to-end smartphone capture)
> - **Physical USB disconnect/reconnect recovery** (only steady-state `USBCameraAdapter(0)` capture and unit-tested reconnect backoff were verified)

---

## 1. USB Webcam Setup (`USBCameraAdapter`)

[`edge/camera_adapters/usb.py`](./edge/camera_adapters/usb.py) uses OpenCV `cv2.CAP_DSHOW` (DirectShow) on Windows (`sys.platform.startswith("win")`).

- **Native Windows Execution**: Run `/edge` natively on Windows (never inside Docker/WSL2, which lacks native USB UVC access).
- **Windows Permissions**: Enable **Windows Settings → Privacy & security → Camera** → **Camera access** and **Let desktop apps access your camera**.
- **Exclusive Locks**: Close Microsoft Teams, Zoom, OBS, or the Windows Camera app before starting `/edge`.
- **USB Bandwidth**: Connect multiple USB webcams to **separate USB root controllers**; avoid unpowered USB hubs that saturate a single host controller.
- **Probe Device Index (RAM-only)**:
  ```powershell
  python -c "import cv2; print([(i, cv2.VideoCapture(i, cv2.CAP_DSHOW).isOpened()) for i in range(4)])"
  ```
  Set `EDGE_CAMERA_SOURCE` in `infra/.env` to the working index.

---

## 2. RTSP / IP Camera Setup (`RTSPCameraAdapter` & MediaMTX)

[`edge/camera_adapters/rtsp.py`](./edge/camera_adapters/rtsp.py) connects to RTSP streams via OpenCV `VideoCapture`, paired with [`infra/mediamtx.yml`](./infra/mediamtx.yml) running natively on Windows:

```powershell
mediamtx.exe infra/mediamtx.yml
```

- **Privacy Invariant (`record: no`, `hls: no`)**: `infra/mediamtx.yml` explicitly disables disk recording (`paths.all_others.record: no`) and HLS segmenting (`hls: no`) on RTSP (`:8554`) and WebRTC (`:8889`).
- **Credential Redaction**: When registering an RTSP camera via `POST /api/v1/cameras`, `redact_source_uri()` in `backend/database.py` strips embedded credentials before storage or API responses.
- **Status**: Live multi-camera RTSP/MediaMTX ingestion is **NOT VERIFIED**.

---

## 3. Phone Camera QR Pairing (`backend/pairing.py`)

Aegis supports ad-hoc smartphone camera ingest via [`backend/pairing.py`](./backend/pairing.py) and [`edge/camera_adapters/phone.py`](./edge/camera_adapters/phone.py):

1. **QR Generation**: An `admin` or `supervisor` calls the pairing QR endpoint (`create_pairing_qr`), which generates a **256-bit random one-use token** (`secrets.token_urlsafe(32)`, 300s default TTL) and stores only its SHA-256 hash in `PairingTokenStore`.
2. **Token Redemption**: The phone scans the QR URL (`https://<LAN_IP>:<PORT>/pair?token=...`), redeems the one-use token, and receives a camera session bearer token (3600s default TTL).
3. **Frame Push Limits**: Frames are capped at **`MAX_FRAME_WIDTH_PX = 640`** @ **2 Hz** JPEG, processed strictly in RAM (`persisted=False`), and discarded immediately after inference.
4. **GPS Consent**: `GPS_SCOPE_NOTE = "GPS is camera/site location only; never individual tracking."` GPS coordinates are cleared if `gps_consent` is `false`.
5. **Status**: End-to-end physical smartphone capture over LAN HTTPS is **NOT VERIFIED**. Also note open security findings `SEC-008` (LAN HTTPS not enforced by FastAPI; no background token pruning) and `SEC-009` (full body read before `MAX_FRAME_BYTES = 10 MiB` check).

---

## 4. LAN & HTTPS Requirements (`mkcert`)

Mobile browsers require a secure HTTPS context for `navigator.mediaDevices.getUserMedia`:

1. **Generate LAN Certificates** (Windows PowerShell):
   ```powershell
   mkcert -install
   New-Item -ItemType Directory -Force -Path certs
   mkcert -cert-file certs/lan-cert.pem -key-file certs/lan-key.pem localhost 127.0.0.1 <YOUR_WINDOWS_LAN_IP>
   ```
2. **Trust Root CA on Phone**: Copy `rootCA.pem` (from `mkcert -CAROOT` — never `rootCA-key.pem`) to the mobile device:
   - **Android**: Settings → Security → Encryption & credentials → Install a certificate → CA certificate.
   - **iOS**: Install profile → Settings → General → About → Certificate Trust Settings → Enable full trust.
3. **Windows Firewall**: Allow inbound TCP on Private LAN profile for backend/MediaMTX ports (e.g., `8000`, `8889`):
   ```powershell
   New-NetFirewallRule -DisplayName "Aegis LAN HTTPS" -Direction Inbound -Protocol TCP -LocalPort 8000,8889 -Action Allow -Profile Private
   ```

---

## 5. Camera Health Monitoring & Reconnection

- **Health Model**: `CameraStreamMonitor` (`edge/camera_adapters/manager.py`) polls adapters using a `BoundedFrameQueue` (default max 4 frames, oldest dropped on overflow) and reports `AdapterHealth` (`healthy`, `degraded`, `offline`).
- **Dashboard & API**: View registered cameras via `GET /api/v1/cameras` or the `CameraWall` component in the Dashboard.
- **Reconnection**: `USBCameraAdapter` and `RTSPCameraAdapter` use exponential backoff (`0.5s` up to `8.0s`). Operators (`admin`, `supervisor`, `security`) can trigger a manual reconnect via:
  ```text
  POST /api/v1/cameras/{camera_id}/reconnect
  ```
  *(Physical USB disconnect/reconnect recovery is **NOT VERIFIED**.)*

---

## 6. Troubleshooting

| Symptom | Cause | Resolution |
| :--- | :--- | :--- |
| `Unable to open USB camera device` | Exclusive lock or WSL2 execution | Close camera apps; run `/edge` natively on Windows; check Windows Camera privacy settings. |
| `NET::ERR_CERT_AUTHORITY_INVALID` | Phone does not trust `mkcert` Root CA | Install `rootCA.pem` from `mkcert -CAROOT` on the phone. |
| `NET::ERR_CERT_COMMON_NAME_INVALID` | Host LAN IP changed via DHCP | Re-run `mkcert` with the new IP and restart TLS termination. |
| Phone connection timeout | Windows Firewall blocking LAN port | Add inbound Private-profile rule for ports `8000` and `8889`. |
