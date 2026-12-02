# CrowdSafety User Manual

## 1. First-Run Setup & Login
1. Open the dashboard (`http://localhost:5173` locally or `https://<host>` via Nginx).
2. On first run, enter your **Venue Name**, **Administrator Username**, and a strong **Password** (10+ characters).
3. On subsequent visits, sign in with your administrator credentials (and 6-digit TOTP code if 2FA is enabled).

## 2. Camera Wall & Sources
- **Video / Demo File:** Select `Video / Demo File`, enter `samples/demo_crowd.mp4` (or upload an MP4/AVI/MOV/MKV file), click **Add**, then click the green **Play** button to test and start streaming.
- **USB Webcam:** Select `USB Webcam (index)` and enter `0` (or `1`), then click **Add** and **Play**.
- **RTSP / ONVIF:** Enter `rtsp://user:pass@ip:port/stream`. Credentials are encrypted when `CS_ENCRYPTION_KEY` is configured and redacted in the UI.
- **Phone Camera (QR):** Click **Connect Phone (QR)**, scan the single-use 2-minute QR code on a phone over HTTPS on the same LAN, allow camera and optional GPS, and click **Allow Camera & Start Streaming**. Phones are marked `Situational` (density/alerts only; tripwires disabled).

## 3. Zones, Tripwires & Rules
1. Open **Zones & Counting**, select a camera, and click on the live canvas to draw a polygon (3+ points) or tripwire line (2 points).
2. Enter calibrated `Area m²`, `Max Occupancy`, and `Density Limit (p/m²)` and save.
3. Open **Rules & Alerts** to add `Overcrowding`, `Intrusion`, `Dwell`, or `Abnormal Motion` rules with cooldown and escalation timers.

## 4. Incidents & Responders
1. Convert any alert to an incident (or log a manual incident) in **Incidents**.
2. Move incidents through `Created → Acknowledged → Assigned → In Progress → Resolved → Closed`, attach field notes/files, and export a **PDF Report**.
3. Add responder contacts in **Responders** and click **Send One-Time Link** to dispatch an expiring `/respond/<token>` page (no login required).

## 5. Analytics, Event Mode, Dark Mode & Hindi
- Use **Analytics** for occupancy trends, floor-plan heatmap, 20-minute congestion forecast, least-crowded exit evacuation suggestion, Event Mode presets (`normal`, `match`, `exam`, `festival`), and CSV/PDF exports.
- Toggle **Dark/Light Mode** and **English / Hindi (`EN / हिं`)** from the top header.
