# Security Audit Register (Phase 6–7)

This register preserves the complete **Phase 6 Security Findings Register (`SEC-001` through `SEC-011`)**, documenting fixed vulnerabilities, **all open Medium findings**, and residual operational risks for Aegis Crowd Safety.

---

## Summary Status

| Severity | Total | Fixed | Open |
| :--- | :---: | :---: | :---: |
| **Critical** | 1 | 1 (`SEC-001`) | 0 |
| **High** | 3 | 3 (`SEC-002`, `SEC-003`, `SEC-004`) | 0 |
| **Medium** | 5 | 2 (`SEC-005`, `SEC-006`) | **3 (`SEC-007`, `SEC-008`, `SEC-009`)** |
| **Low** | 2 | 2 (`SEC-010`, `SEC-011`) | 0 |
| **Total** | **11** | **8** | **3** |

---

## Complete Findings Register (`SEC-001` – `SEC-011`)

| ID | Severity | Status | Component / Area | Finding & Remediation / Current State |
| :--- | :--- | :---: | :--- | :--- |
| **SEC-001** | **Critical** | **FIXED** | Authentication & Authorization (`backend/auth.py`, `backend/main.py`, `backend/routes/*`) | Unauthenticated / weak-default access to sensitive control-plane and telemetry endpoints. Remediated with PBKDF2 password hashing, HS256 JWT verification (`hmac.compare_digest`), and FastAPI RBAC enforcement across protected routes. |
| **SEC-002** | **High** | **FIXED** | WebSocket Authentication & Origin Checks (`backend/ws.py`) | Unauthenticated WebSocket subscriptions or missing origin/token validation. Remediated with JWT validation and role/origin enforcement on WebSocket handshake. |
| **SEC-003** | **High** | **FIXED** | Camera Source URI / Credential Leakage (`backend/database.py`, `backend/routes/cameras.py`) | RTSP/camera `source_uri` credentials exposed in API responses or logs. Remediated via `redact_source_uri()` before persistence/serialization. |
| **SEC-004** | **High** | **FIXED** | Calibration / Homography Input Validation (`backend/routes/calibration.py`, `edge/fusion/homography.py`) | Unvalidated homography/calibration payloads risking malformed matrix transforms or injection. Remediated with strict schema validation and geometric bounds checks. |
| **SEC-005** | **Medium** | **FIXED** | CORS & Security Headers (`backend/main.py`, `backend/middleware.py`) | Permissive CORS / missing HTTP security headers. Remediated with explicit `CORSMiddleware` allow-lists and `SecurityHeadersMiddleware`. |
| **SEC-006** | **Medium** | **FIXED** | API Rate Limiting (`backend/middleware.py`) | Missing request throttling on auth/API endpoints. Remediated with `SlidingWindowRateLimiter` middleware (see Residual Risks for single-process scope). |
| **SEC-007** | **Medium** | **OPEN** | Responder PWA Auth Storage (`responder-pwa/src/api/client.ts`) | **OPEN**: Responder PWA stores the bearer JWT in `window.localStorage` (`TOKEN_STORAGE_KEY`), which is accessible to any script executing in the origin (XSS token theft risk). Remediation requires migrating to `HttpOnly; Secure; SameSite=Strict` cookies or short-lived tokens with BFF session handling. |
| **SEC-008** | **Medium** | **OPEN** | Phone Pairing LAN Host, HTTPS & Token Pruning (`backend/pairing.py`) | **OPEN**: `PairingTokenStore` relies on LAN host/HTTPS configuration (which requires `mkcert` / TLS termination not enforced in-app) and lacks background pruning of expired pairing records/sessions over long uptimes. |
| **SEC-009** | **Medium** | **OPEN** | Phone Frame Upload Buffering (`backend/pairing.py`) | **OPEN**: Frame ingestion reads the full request body into memory before enforcing `MAX_FRAME_BYTES` (`10 * 1024 * 1024` / 10 MiB), allowing a single oversized request to spike process RAM prior to rejection. Remediation requires streaming chunked reads or reverse-proxy `client_max_body_size` enforcement. |
| **SEC-010** | **Low** | **FIXED** | Timing-Safe Comparisons (`backend/auth.py`, `backend/pairing.py`) | Non-constant-time token/signature comparisons replaced with `hmac.compare_digest`. |
| **SEC-011** | **Low** | **FIXED** | Audit Log & Error Sanitization (`backend/database.py`, `backend/main.py`) | Internal stack traces and sensitive fields sanitized from HTTP error responses and audit records. |

---

## Open Medium Findings — Detailed Tracking

### `SEC-007`: PWA `localStorage` JWT Persistence
- **Location**: `responder-pwa/src/api/client.ts`
- **Risk**: If an XSS vulnerability or compromised third-party dependency executes in the PWA origin, `window.localStorage.getItem(TOKEN_STORAGE_KEY)` exposes the responder JWT.
- **Mitigation Until Closed**: Enforce strict CSP headers, keep `npm audit` at `0` vulnerabilities, and avoid untrusted third-party scripts.

### `SEC-008`: `pairing.py` LAN Host / HTTPS / Pruning
- **Location**: `backend/pairing.py`
- **Risk**: Without TLS (`mkcert` LAN HTTPS) or strict host validation, pairing URLs and bearer session tokens transmitted over local Wi-Fi are vulnerable to passive interception; expired `_PairingRecord` entries remain in `self._tokens` until process restart unless pruned.
- **Mitigation Until Closed**: Deploy behind `mkcert` LAN HTTPS / reverse proxy and schedule periodic cleanup or process restarts during drills.

### `SEC-009`: Full-Body Read Before `MAX_FRAME_BYTES`
- **Location**: `backend/pairing.py`
- **Risk**: `MAX_FRAME_BYTES` (10 MiB) is checked after reading the incoming frame payload, creating a transient memory amplification vector on unthrottled or malicious uploads.
- **Mitigation Until Closed**: Enforce request body size limits at the reverse proxy / ASGI server layer and convert the upload handler to incremental streaming reads with an early byte-count abort.

---

## Residual Risks
1. **Single-Process In-Memory Security State**: `SlidingWindowRateLimiter` (`backend/middleware.py`) and `PairingTokenStore` (`backend/pairing.py`) store state in process RAM; multi-worker deployments (`uvicorn --workers > 1`) would split rate-limit counters and pairing token tables across workers.
2. **Default / Local Development Secrets**: Production deployments must override default JWT signing secrets and configure explicit `ALLOWED_ORIGINS` before exposure on any shared network.
3. **Unverified TLS & External Transport**: Physical LAN HTTPS (`mkcert`) and live external notification webhooks (Telegram / Web Push) have not been end-to-end verified in hardware trials (see [KNOWN_LIMITATIONS.md](./KNOWN_LIMITATIONS.md)).
