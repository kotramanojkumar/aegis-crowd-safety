# AI-Powered, Privacy-Preserving Crowd Monitoring, Risk Assessment and Emergency Response Management System

Web-only AI crowd monitoring, ATZRI multi-signal risk assessment, and emergency response management platform.

## How Live Monitoring Works (Plain Language)

```text
source (samples/demo.mp4, USB webcam, phone camera, or RTSP/HTTP)
  > vision (OpenCV reads frames + YOLO11/ByteTrack detects & tracks people)
  > event bus / Redis (publishes per-frame boxes, track IDs, and live count)
  > backend (FastAPI receives telemetry & serves MJPEG stream + /api/v1/*)
  > WebSocket (/ws/live & /ws/debug push updates every second)
  > browser (Camera Wall shows video with boxes + live count; /debug shows stage health)
```

## One Command to Run Locally (Windows)

```powershell
.\scripts\run_local.ps1
```

Then open:
- **Dashboard:** http://localhost:5173 (on first run, create your admin password; the looping demo camera `samples/demo.mp4` starts automatically)
- **Pipeline Debug Page:** http://localhost:5173/debug (green/red status for Video Opened, Detections, Redis/Bus, WebSocket, USB, and Phone Pairing)
- **Swagger API Docs:** http://127.0.0.1:8000/docs

## Adding a USB Camera
1. Click **Add USB Camera** on the Camera Wall (probes indices `0–9` using `DSHOW -> MSMF -> default` on Windows and sets MJPG).
2. Click **Rescan devices** if you just plugged in the camera, select the device, and click **Save & Stream**.

## Phone Camera Pairing (Requires HTTPS)
Mobile browsers block camera and GPS access on plain `http://` LAN addresses. Choose one of these free HTTPS options:

- **Option A (Recommended — Cloudflare Tunnel):**
  ```powershell
  cloudflared tunnel --url http://localhost:5173
  ```
  Copy the `https://xxxx.trycloudflare.com` URL, click **Connect Phone (QR)** on the Camera Wall, paste it into **Public HTTPS URL**, click **Update QR**, and scan with your phone.
- **Option B (Local HTTPS on LAN):**
  1. Generate local certs for your LAN IP: `.\.venv\Scripts\python.exe scripts\setup_local_tls.py <YOUR_LAN_IP>`
  2. Trust `certs\rootCA.cer` on your phone.
  3. Open Windows Firewall for Private networks (run as Administrator):
     ```powershell
     powershell -ExecutionPolicy Bypass -File .\scripts\open_firewall.ps1
     ```
  4. Start Vite with HTTPS enabled: `$env:CS_HTTPS = "1"; cd frontend; npm run dev`
