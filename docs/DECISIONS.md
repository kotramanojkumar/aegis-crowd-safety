# Architecture Decision Records (ADRs)

This document records the Phase 0 and Phase 1 architectural decisions for **Aegis Crowd Safety**.

---

## ADR-001: Tauri v2 for Operator Desktop Shell
- **Status**: Accepted
- **Context**: Command-center operators on Windows need a reliable, low-overhead desktop wrapper around the web dashboard with native OS integration, without shipping a heavy bundled Chromium runtime like Electron.
- **Decision**: Use **Tauri v2** (dual-licensed **MIT / Apache-2.0**).
- **Consequences**: Smaller binary footprint, lower RAM usage alongside edge inference, and permissive licensing. Requires Rust toolchain when building the desktop shell.

---

## ADR-002: Native Windows Edge (`/edge` + `mediamtx.exe`) vs. Docker USB Passthrough
- **Status**: Accepted
- **Context**: Docker Desktop on Windows runs containers inside a WSL2 Linux VM, which does not natively expose USB UVC webcams without fragile `usbipd-win` kernel attachment steps.
- **Decision**: Run `/edge` (Python inference & ingest) and `mediamtx.exe` **natively on Windows**, while keeping PostgreSQL+PostGIS, Valkey, and OSRM in `infra/docker-compose.yml`.
- **Consequences**: Reliable plug-and-play USB webcam access and direct Intel OpenVINO / ONNX Runtime CPU/GPU execution on the Windows host. Requires a native Python virtual environment for `/edge`.

---

## ADR-003: YOLOX-Nano + DM-Count + ByteTrack Inference Pipeline
- **Status**: Accepted
- **Context**: We need accurate crowd counting across both sparse/medium scenes (individual detections + flow vectors) and dense crowds (where bounding-box detectors saturate), while avoiding AGPL-3.0 copyleft obligations (Ultralytics YOLO).
- **Decision**: Combine **YOLOX-Nano** (`Apache-2.0`) for individual detection, **ByteTrack** (`MIT`) for ephemeral in-RAM flow/velocity tracking, and **DM-Count** (`MIT`) for high-density crowd density map estimation, executed via **ONNX Runtime** (`MIT`) / **OpenVINO** (`Apache-2.0`).
- **Consequences**: Clean permissive licensing across the entire ML stack and robust coverage across density regimes.

---

## ADR-004: Valkey 8 (`BSD-3-Clause`) Over Redis
- **Status**: Accepted
- **Context**: Recent Redis versions moved to source-available licenses (RSALv2 / SSPLv1), introducing commercial and distribution friction.
- **Decision**: Use **Valkey 8** (`valkey/valkey:8-alpine`, **BSD-3-Clause**) for real-time pub/sub, ephemeral zone telemetry caching, and responder location TTLs.
- **Consequences**: Wire-compatible with Redis clients while preserving permissive BSD-3-Clause licensing.

---

## ADR-005: Phone Camera Ingest via 640px @ 2 Hz LAN HTTPS JPEG
- **Status**: Accepted
- **Context**: Field deployments often need rapid ad-hoc camera coverage from mobile phones on a local Wi-Fi/LAN without requiring native mobile app installation.
- **Decision**: Support browser-based phone camera ingest over **LAN HTTPS** (provisioned with `mkcert`, `BSD-3-Clause`, so `getUserMedia` is permitted by mobile browsers), capped at **640px max width @ 2 Hz** JPEG frames.
- **Consequences**: Low LAN bandwidth overhead, predictable edge CPU load, and zero app-store friction. Requires trusting the local `mkcert` root CA on participating phones.

---

## ADR-006: Strict RAM-Only Frame Separation (0s Disk Persistence)
- **Status**: Accepted
- **Context**: Persisting raw crowd video or images creates severe privacy, consent, and data-breach liabilities.
- **Decision**: Enforce **strict RAM-only frame processing** across `mediamtx.exe` (`record: no`) and `/edge`. Raw frames are never written to disk, database, or object storage; they are discarded/overwritten in RAM immediately after inference. Only anonymized aggregate telemetry (zone count, density, flow magnitude, bounding/heatmap summaries without biometrics) leaves `/edge`.
- **Consequences**: 0s media retention by design, minimizing privacy risk and storage requirements. Debugging relies on synthetic `/sim` replays and anonymized telemetry logs rather than saved CCTV clips.
