# Privacy & Data Protection Architecture

Aegis Crowd Safety is engineered on a **privacy-by-design** foundation. Crowd safety monitoring must protect people from crushes and bottlenecks without building a surveillance or biometric tracking system.

> **Legal Disclaimer**: This document describes **engineering alignment** with data protection principles, including the **Indian Digital Personal Data Protection (DPDP) Act, 2023**. It is **not** a legal certification or formal legal opinion. Organizations deploying Aegis must conduct their own legal and compliance review for their jurisdiction and venue.

---

## 1. Zero Face Recognition & Zero Biometrics
- Aegis **does not** perform facial recognition, facial detection/alignment for identity, gait recognition, or cross-camera person re-identification (Re-ID).
- Models used (**YOLOX-Nano** and **DM-Count**) estimate person presence and crowd density only.
- **ByteTrack** assigns ephemeral, per-camera integer track IDs solely in RAM to compute short-window crowd flow speed and direction; these IDs are never linked to real-world identities and are never persisted.

## 2. Zero-Second (0s) Frame Persistence — Strictly RAM-Only
- **No Disk Writes**: Raw video frames from USB webcams, RTSP streams, or phone LAN HTTPS JPEG ingest are processed **exclusively in RAM** on the native `/edge` node.
- **MediaMTX**: Configured with `record: no` in `infra/mediamtx.yml`.
- **Immediate Disposal**: Once inference completes for a frame, the frame buffer is overwritten/released in memory. Zero images or video clips are written to disk, PostgreSQL, Valkey, or external storage.
- **Telemetry Boundary**: Only anonymized aggregate metrics (zone ID, timestamp, estimated headcount, density level, aggregate flow vector, and anonymized alert state) are emitted from `/edge` to `/backend`.

## 3. Purpose Limitation
- Telemetry and alerts are collected and processed **strictly for crowd safety, bottleneck/crush prevention, and emergency responder dispatch**.
- System data is not used for marketing, footfall monetization, law enforcement identification, or individual behavioral profiling.

## 4. Responder GPS: Explicit Consent & Freshness
- **Explicit Opt-In**: Field responders share GPS coordinates only after explicit opt-in during an active shift/session.
- **Freshness & TTL**: Responder coordinates stored in **Valkey** carry a strict Time-To-Live (TTL) and freshness timestamp. Stale locations automatically expire and are purged from memory.
- **Shift Termination**: Ending a responder session immediately stops location transmission and removes active location state.

## 5. Retention Limits
- **Raw Video / Frames**: **0 seconds** (never persisted).
- **Ephemeral In-Memory State (Valkey)**: Bounded by short TTLs (seconds to minutes) for live zone state and active responder coordinates.
- **Aggregate Zone Telemetry & Alert Audit Logs (PostgreSQL)**: Contains zero PII or media; subject to configurable retention limits (recommended default: 30–90 days for post-incident safety audits, then purged).

## 6. Indian DPDP Act 2023 — Engineering Alignment
- **Data Minimization**: By never persisting raw video or biometric identifiers, Aegis avoids storing personal data from crowd members at the source.
- **Purpose Limitation & Notice**: Responder telemetry is tied to explicit shift consent and clear operational purpose (safety dispatch).
- **Storage Limitation**: Strict 0s media retention and bounded TTL/audit retention prevent indefinite data accumulation.
- **Security Safeguards**: Local LAN HTTPS (`mkcert` TLS) for phone ingest, environment-isolated secrets, and least-privilege service boundaries.
