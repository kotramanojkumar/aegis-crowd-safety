# Privacy, Security & Compliance Notes

## Privacy by Default
- **Anonymous Counting:** CrowdSafety detects and tracks anonymous bounding boxes (`class=0` person). No facial recognition or biometric identity matching is performed.
- **Optional Face Blur:** Operators can toggle head-region Gaussian blur on live MJPEG streams and stored alert snapshots (`venue_settings.blur_faces`).
- **Phone Consent:** The `/connect` mobile page displays explicit consent text, a persistent `THIS PHONE IS STREAMING` banner, an auto-stop timer, and a one-tap Stop button.

## India DPDP Act 2023 & Signage Guidance
- **Notice & Purpose Limitation:** Venues deploying CCTV/crowd analytics should display visible signage informing visitors of automated crowd-safety monitoring and emergency response usage.
- **Storage Limitation:** Alert snapshots and short clips are automatically purged after `retention_days` (default `14` days) via `infra/scripts/retention.py`.
- **Access Control:** Single-administrator Argon2id + JWT authentication with audit logging (`audit_log`), encrypted RTSP credentials (`Fernet`), and single-use/expiring tokens for phone pairing and field responders.
