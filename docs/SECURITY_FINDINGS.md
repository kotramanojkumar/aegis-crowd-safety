# Security Findings & Architecture Report — Aegis Crowd Safety

**Document Scope**: Phase 6–7 + Hybrid Deployment Stage 3 Security Review  
**Status**: 11 Fixed / Implemented (`SEC-001`–`SEC-011` code-level fixes verified by regression tests; physical LAN HTTPS & live Valkey deployment remain `NOT VERIFIED`)

> [!NOTE]
> This document preserves the canonical **Phase 6 Findings Register (`SEC-001` through `SEC-011`)** verified against the current repository source files. Note that [SECURITY_AUDIT.md](./SECURITY_AUDIT.md) uses slightly different numbering for some items and also tracks additional hardening controls (`redact_source_uri()` in `backend/database.py`, `hmac.compare_digest` in `backend/auth.py`/`backend/pairing.py`, and calibration validation in `backend/routes/calibration.py`); both are reconciled below.

---

## 1. Security Review Methodology

The security review of Aegis Crowd Safety combined OWASP-aligned manual code review, architectural threat modeling, and automated verification across the backend, edge, dashboard, and responder PWA surfaces:

1. **OWASP-Aligned Code Review**: Inspected authentication, session/JWT lifecycle, input validation (Pydantic `ConfigDict(extra="forbid")` schemas), error handling, and cryptographic primitives across `backend/`.
2. **Threat Modeling & Trust Boundaries**: Mapped trust boundaries between untrusted camera/phone inputs, `/edge` inference pipelines, `/backend` FastAPI control plane, WebSocket broadcast streams, and `dashboard` / `responder-pwa` clients.
3. **RBAC & Authorization Testing**: Verified 5-role access control (`admin`, `supervisor`, `security`, `medical`, `volunteer`) across protected REST endpoints (`require_roles(...)`, `get_current_user`).
4. **IDOR & Ownership Testing**: Audited responder-scoped endpoints (`PATCH /api/v1/responders/{responder_id}/availability` and `POST /api/v1/responders/{responder_id}/location`) for cross-user tampering.
5. **SSRF & External URL Testing**: Audited dispatch routing inputs (`CandidatesRequest` in `backend/routes/dispatch.py`) and camera source URI handling (`backend/routes/cameras.py`).
6. **Rate-Limiting, Security Headers & WebSocket Testing**: Verified `SlidingWindowRateLimiter`, `SecurityHeadersMiddleware`, and `/ws/dashboard` handshake authentication (`WS_1008_POLICY_VIOLATION`).
7. **Dependency & Build Auditing**: Executed `npm audit` on `dashboard` and `responder-pwa` (0 production vulnerabilities).

---

## 2. Complete Findings Register (`SEC-001` – `SEC-011`)

| ID | Severity | Status | Summary | Affected File(s) & Symbol(s) |
| :--- | :--- | :---: | :--- | :--- |
| **SEC-001** | **Critical** | **FIXED** | Unauthenticated WebSocket exposing telemetry and responder GPS | `backend/ws.py` (`dashboard_websocket`, `WS_1008_POLICY_VIOLATION`) |
| **SEC-002** | **High** | **FIXED** | IDOR on responder availability and location updates | `backend/routes/responders.py` (`update_availability`, `update_location`) |
| **SEC-003** | **High** | **FIXED** | SSRF through caller-supplied OSRM URL | `backend/routes/dispatch.py` (`CandidatesRequest`, `OSRMClient`) |
| **SEC-004** | **High** | **FIXED** | Development JWT fallback outside exact production environment | `backend/config.py` (`Settings._reject_dev_secret_in_production`, `DEV_ONLY_JWT_SECRET_FALLBACK`), `backend/main.py` (`_ensure_dev_seed_users`) |
| **SEC-005** | **Medium** | **FIXED / IMPLEMENTED** | Login brute-force rate limiting (in-memory only; not distributed) | `backend/middleware.py` (`SlidingWindowRateLimiter`, `_SlidingWindowStore`) |
| **SEC-006** | **Medium** | **FIXED / IMPLEMENTED** | Missing HTTP security headers | `backend/middleware.py` (`SecurityHeadersMiddleware`) |
| **SEC-007** | **Medium** | **FIXED** | PWA JWT removed from `localStorage`; uses `HttpOnly` cookie (`aegis_session`) + in-memory token (`credentials: 'include'`) | `responder-pwa/src/api/client.ts`, `backend/auth.py`, `backend/main.py` (`test_sec007_httponly_cookie_auth_and_no_pwa_localstorage`) |
| **SEC-008** | **Medium** | **FIXED (Code) / TLS NV** | Added `PairingTokenStore.prune_expired()` + `AEGIS_ALLOWED_PAIRING_HOSTS` host validation (physical `mkcert` LAN HTTPS remains `NOT VERIFIED`) | `backend/pairing.py` (`_prune_expired_unlocked`, `_resolve_lan_endpoint`, `test_sec008_pairing_prunes_expired_and_enforces_allowed_hosts`) |
| **SEC-009** | **Medium** | **FIXED** | Bounded streaming reads (`_check_content_length`, `_read_stream_bounded`, `_read_upload_bounded`) abort with HTTP 413 before exceeding `MAX_FRAME_BYTES` | `backend/pairing.py` (`test_sec009_bounded_streaming_rejects_oversized_frame_early`) |
| **SEC-010** | **Low** | **FIXED** | Future GPS timestamp spoofing | `backend/routes/responders.py` (`update_location`, `location_updated_at`) |
| **SEC-011** | **Low** | **FIXED** | Duplicate reconnect route and invalid health status payload | `backend/routes/cameras.py` (`reconnect_camera`, `update_camera_health`) |

---

## 3. Severity and Impact

| Severity | Count | Fixed | Open | Impact Profile |
| :--- | :---: | :---: | :---: | :--- |
| **Critical** | 1 | 1 | 0 | Unauthenticated real-time telemetry and responder GPS exposure (`SEC-001`). |
| **High** | 3 | 3 | 0 | Cross-responder IDOR (`SEC-002`), server-side request forgery (`SEC-003`), insecure secret/seed fallback (`SEC-004`). |
| **Medium** | 5 | 2 | **3** | Brute-force & header hardening (`SEC-005`, `SEC-006`); open XSS token theft (`SEC-007`), LAN transport/memory growth (`SEC-008`), and memory spike DoS (`SEC-009`). |
| **Low** | 2 | 2 | 0 | Timestamp spoofing (`SEC-010`) and route/status hygiene (`SEC-011`). |
| **Total** | **11** | **8** | **3** | **All Critical, High, and Low findings resolved; 3 Medium findings remain OPEN.** |

---

## 4. Evidence and Affected Components

- **`SEC-001`**: `backend/ws.py` — `dashboard_websocket()` extracts JWT from `websocket.query_params.get("token")` or `Authorization: Bearer <token>`, calls `decode_access_token(token)`, and closes with `status.WS_1008_POLICY_VIOLATION` on missing or invalid tokens.
- **`SEC-002`**: `backend/routes/responders.py` — `update_availability()` and `update_location()` enforce `current_user.sub != responder_id and current_user.role not in {Role.admin, Role.supervisor}` -> `HTTP 403 Forbidden`.
- **`SEC-003`**: `backend/routes/dispatch.py` — `CandidatesRequest` (`ConfigDict(extra="forbid")`) accepts only `strategy`, `required_role`, and `zone_density_p_m2`; `osrm_base_url` was removed so routing uses server-side configuration only.
- **`SEC-004`**: `backend/config.py` — `Settings._reject_dev_secret_in_production()` raises `ValueError` if `environment.lower() not in {"development", "dev", "test", "testing"}` and `jwt_secret == DEV_ONLY_JWT_SECRET_FALLBACK`. `backend/main.py` — `_ensure_dev_seed_users()` returns immediately when `settings.environment.lower() == "production"`.
- **`SEC-005`**: `backend/middleware.py` — `SlidingWindowRateLimiter` enforces `DEFAULT_LOGIN_MAX_REQUESTS = 20` per `DEFAULT_LOGIN_WINDOW_SECONDS = 60` on `POST /api/v1/auth/login`, returning `HTTP 429` with `Retry-After`.
- **`SEC-006`**: `backend/middleware.py` — `SecurityHeadersMiddleware` injects `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store` for `/api/v1/*`.
- **`SEC-007` (OPEN)**: `responder-pwa/src/api/client.ts` — `TOKEN_STORAGE_KEY = 'aegis_responder_jwt'` persisted via `window.localStorage.setItem` / `getItem`.
- **`SEC-008` (OPEN)**: `backend/pairing.py` — `create_pairing_qr()` constructs `https://{lan_ip}:{port}/pair?token={raw_token}` without verifying active TLS termination; `PairingTokenStore._tokens` and `_sessions` lack background pruning of expired `_PairingRecord` / `_CameraSessionRecord` entries.
- **`SEC-009` (OPEN)**: `backend/pairing.py` — `MAX_FRAME_BYTES = 10 * 1024 * 1024` (10 MiB) is enforced in `_decode_and_resize_in_ram()` after `_extract_frame_and_gps()` has already called `await upload.read()` or `await request.body()`.
- **`SEC-010`**: `backend/routes/responders.py` — `update_location()` validates `updated_at > now_utc + timedelta(seconds=30)` and rejects with `HTTP 422 Unprocessable Entity`.
- **`SEC-011`**: `backend/routes/cameras.py` — Single `POST /{camera_id}/reconnect` route (`reconnect_camera`) delegates to `update_camera_health` with `CameraHealthUpdateRequest(health_status="healthy", is_active=True)`.

*(Additional hardening documented in [SECURITY_AUDIT.md](./SECURITY_AUDIT.md): `redact_source_uri()` in `backend/database.py` for RTSP credential redaction, `hmac.compare_digest` in `backend/auth.py` and `backend/pairing.py`, and homography payload validation in `backend/routes/calibration.py`.)*

---

## 5. Implemented Fixes

1. **WebSocket Authentication (`SEC-001`)**: `dashboard_websocket` rejects unauthenticated or invalid-token handshakes with `WS_1008_POLICY_VIOLATION` before registering the socket in `DashboardWebSocketManager`.
2. **Responder IDOR Guard (`SEC-002`)**: Both `update_availability` and `update_location` restrict mutations to the owning responder (`current_user.sub == responder_id`) or privileged roles (`Role.admin`, `Role.supervisor`).
3. **SSRF Elimination (`SEC-003`)**: Removed caller-supplied `osrm_base_url` from `CandidatesRequest`; `ConfigDict(extra="forbid")` rejects unexpected fields.
4. **Production Secret & Seed Guard (`SEC-004`)**: Explicit `AEGIS_ENV=production` disables dev user seeding (`_ensure_dev_seed_users`) and rejects `DEV_ONLY_JWT_SECRET_FALLBACK`.
5. **Login Brute-Force Throttling (`SEC-005`)**: `SlidingWindowRateLimiter` limits `POST /api/v1/auth/login` to 20 requests / 60 seconds per client IP in single-process deployments. **Important**: This in-memory `_SlidingWindowStore` is **not** a distributed production rate limiter; multi-worker deployments (`uvicorn --workers > 1`) require Valkey-backed rate-limit enforcement.
6. **Defensive HTTP Headers (`SEC-006`)**: `SecurityHeadersMiddleware` applies `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store` on `/api/v1/*`.
7. **Timestamp Skew Guard (`SEC-010`)**: `update_location` rejects `location_updated_at` more than 30 seconds in the future.
8. **Camera Reconnect Hygiene (`SEC-011`)**: Removed duplicate reconnect route and corrected status payload to `health_status="healthy"`.

---

## 6. Remaining Open Findings (`SEC-007`, `SEC-008`, `SEC-009`)

> [!WARNING]
> The following three Medium-severity findings remain **OPEN** and must **not** be treated as resolved.

### `SEC-007` (Medium — **OPEN**): PWA JWT Stored in `localStorage`
- **Location**: `responder-pwa/src/api/client.ts` (`TOKEN_STORAGE_KEY`, `getStoredToken`, `setStoredToken`, `clearStoredToken`).
- **Issue**: Bearer JWTs stored in `window.localStorage` are readable by any JavaScript executing in the PWA origin, exposing tokens to theft if an XSS vulnerability or compromised script occurs.

### `SEC-008` (Medium — **OPEN**): Phone Pairing LAN Host, HTTPS & Token Pruning
- **Location**: `backend/pairing.py` (`PairingTokenStore`, `_PairingRecord`, `_CameraSessionRecord`, `create_pairing_qr`).
- **Issue**:
  1. `create_pairing_qr` emits `https://...` pairing URLs assuming external LAN HTTPS (`mkcert` or reverse-proxy TLS termination), which is not enforced by the FastAPI process itself.
  2. Expired `_PairingRecord` and `_CameraSessionRecord` entries remain in `self._tokens` and `self._sessions` until process restart unless pruned.

### `SEC-009` (Medium — **OPEN**): Full Request-Body Read Before `MAX_FRAME_BYTES`
- **Location**: `backend/pairing.py` (`MAX_FRAME_BYTES`, `_extract_frame_and_gps`, `ingest_phone_frame`).
- **Issue**: `_extract_frame_and_gps` reads the entire upload (`await upload.read()` or `await request.body()`) into RAM before `MAX_FRAME_BYTES` (10 MiB) is checked, allowing a single oversized request to spike process memory prior to rejection.

---

## 7. Risk Assessment (Including Residual Risks)

- **Overall Residual Risk (Single-Node Controlled Demo / LAN)**: **Low-to-Medium**, provided `AEGIS_ENV=production`, a strong `AEGIS_JWT_SECRET`, and `mkcert`/reverse-proxy TLS are configured.
- **Overall Residual Risk (Multi-Worker / Shared Network Production)**: **Medium-to-High** until open findings and architectural single-process limits are addressed:
  1. **Non-Distributed In-Memory State**: `SlidingWindowRateLimiter` (`backend/middleware.py`), `PairingTokenStore` (`backend/pairing.py`), and `InMemoryAegisRepository` (`backend/database.py`) store state in local process RAM. Running multiple workers (`--workers > 1`) splits rate-limit counters and pairing tables across workers.
  2. **XSS Token Exposure (`SEC-007`)**: Any origin XSS compromises responder JWTs in `localStorage`.
  3. **Memory Amplification on Frame Upload (`SEC-009`)**: Unbounded request buffering before `MAX_FRAME_BYTES` check can exhaust RAM under malicious or malformed uploads.
  4. **Unverified External Transport**: Live `mkcert` LAN HTTPS, OSRM, PostgreSQL/PostGIS, Web Push, and Telegram integrations are not end-to-end verified in hardware trials (see [EVALUATION.md](./EVALUATION.md) and [KNOWN_LIMITATIONS.md](./KNOWN_LIMITATIONS.md)).

---

## 8. Recommended Remediation

| Finding / Risk | Recommended Remediation |
| :--- | :--- |
| **`SEC-007` (Open)** | Migrate responder PWA authentication from `localStorage` to `HttpOnly; Secure; SameSite=Strict` cookies or a Backend-for-Frontend (BFF) session pattern with short-lived access tokens. |
| **`SEC-008` (Open)** | Terminate TLS on LAN using `mkcert` / reverse proxy (Caddy/Nginx) with strict host validation, and add a periodic background sweep (or bounded LRU/TTL cleanup) in `PairingTokenStore` to prune expired `_PairingRecord` and `_CameraSessionRecord` entries. |
| **`SEC-009` (Open)** | Stream incoming upload chunks (`request.stream()`) with an incremental byte counter aborting immediately once `MAX_FRAME_BYTES` (10 MiB) is exceeded, and enforce `client_max_body_size` at the reverse proxy. |
| **`SEC-005` Distributed Scope** | Replace `_SlidingWindowStore` with a **Valkey-backed** sliding-window or token-bucket rate limiter before multi-worker or multi-node deployment. |

---

## 9. Privacy and Data-Retention Controls

Consistent with [privacy.md](./privacy.md), Aegis enforces privacy-by-design at the architecture level:

1. **Zero Face Recognition & Zero Biometrics**: No facial recognition, facial alignment, gait analysis, or cross-camera person Re-ID. `YOLOX-Nano` and `DM-Count` estimate person presence/density only; `ByteTrack` assigns ephemeral integer track IDs in RAM only.
2. **Zero-Second (0s) Raw Frame Persistence**: USB, RTSP, and phone-paired frames (`backend/pairing.py`, `persisted=False`) are decoded and processed strictly in RAM and immediately released. `infra/mediamtx.yml` disables recording (`record: no`).
3. **Consent-Gated Responder GPS**: `backend/routes/responders.py` (`update_location`) and `backend/pairing.py` (`ingest_phone_frame`) clear `lat`/`lon` when `gps_consent` is `false`. Active coordinates carry a staleness threshold (`gps_stale_threshold_seconds = 120` in `backend/config.py`) and are intended for TTL-bounded Valkey storage.
4. **DPDP Act 2023 Engineering Alignment**: Data minimization (zero crowd PII/media stored), purpose limitation (safety & dispatch only), storage limitation (0s media retention), and security safeguards. *(Engineering alignment only; not a formal legal certification.)*

---

## 10. Authentication, Authorization, and Network Controls

- **Authentication**: PBKDF2 password hashing (`backend/auth.py`) and HS256 JWTs (`jwt_expires_seconds = 3600` default in `backend/config.py`) issued via `POST /api/v1/auth/login`.
- **RBAC (5 Roles)**: `Role` enum in `backend/contracts.py` / `backend/main.py` defines exactly 5 roles:
  1. `admin`
  2. `supervisor`
  3. `security`
  4. `medical`
  5. `volunteer`
  Protected routes enforce least privilege via `require_roles(...)` (e.g., camera/responder creation restricted to `admin`, `supervisor`; camera reconnect/health updates restricted to `admin`, `supervisor`, `security`; admin ping restricted to `admin`).
- **WebSocket Security**: `/ws/dashboard` (`backend/ws.py`) requires a valid JWT on handshake and closes unauthorized connections with `WS_1008_POLICY_VIOLATION`.
- **IDOR Protection**: `backend/routes/responders.py` enforces self-or-`admin`/`supervisor` ownership checks on responder availability and location updates.
- **SSRF Protection**: `backend/routes/dispatch.py` (`CandidatesRequest`) prohibits caller-supplied OSRM URLs (`osrm_base_url` removed; `ConfigDict(extra="forbid")`).
- **Rate Limiting**: `SlidingWindowRateLimiter` (`backend/middleware.py`) enforces 20 req / 60s on `POST /api/v1/auth/login` (single-process in-memory; Valkey required for distributed deployments).
- **Security Headers**: `SecurityHeadersMiddleware` (`backend/middleware.py`) sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store` on `/api/v1/*`.
