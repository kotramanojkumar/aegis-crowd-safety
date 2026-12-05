# Phase 6: Security Assessment Report

## 1. Scope & Methodology
Inspected authentication (`routes_auth.py`, `security.py`, `config.py`), RBAC & multi-venue isolation (`rbac.py`, `routes_orgs_venues.py`), API routes, WebSockets (`routes_ws.py`), PWA & Service Worker (`sw.js`, `ResponderPwaApp.tsx`), database (`db.py`, `models.py`), and `npm audit` / Python dependency inventory.

## 2. Findings Classified by Severity

| Severity | Type | Finding | Status |
| :--- | :--- | :--- | :--- |
| **High** | Verified | **Missing Server-Side Access Token Revocation on Logout/Deactivation**: `create_token` lacked a `jti` claim and `/logout` only cleared cookies, leaving active bearer tokens valid until expiry (`900s`). | Remediated in Phase 6 (`jti` + revocation store checked in `get_current_admin` & `websocket_live`) |
| **Medium** | Verified | **Missing HTTP Security Response Headers**: Responses lacked `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and `Cache-Control: no-store` on API routes. | Remediated in Phase 6 (`SecurityHeadersMiddleware`) |
| **Medium** | Verified | **No Global Request Size Limit / Security Anomaly Monitor**: Repeated 401/403 spikes and oversized payloads lacked centralized middleware detection. | Remediated in Phase 6 (`SecurityMonitor` + 15 MB body limit) |
| **Medium** | Verified (Dev-only) | **`@vitest/mocker` Moderate Advisory (`GHSA-82fw-gwwq-j7x9`)**: Reported by `npm audit` in `frontend` devDependencies; not included in production `frontend/dist` bundle. | Residual (dev-only; upgrade Vitest in maintenance window) |
| **Low** | Verified | **Missing Automated DB Backup/Integrity Verification Utility**: No built-in SQLite online backup + SHA-256 verification & restore utility. | Remediated in Phase 6 (`backend/app/backup.py`) |
| **Informational** | Potential Risk | **Ephemeral `CS_JWT_SECRET` Fallback**: When `CS_JWT_SECRET` is unset, `Settings` generates a random secret per process; multi-worker production deployments must set `CS_JWT_SECRET` explicitly. | Documented in deployment & Phase 6 docs |

## 3. Residual Risks & Limitations
- Penetration testing with external scanners (OWASP ZAP, Semgrep CE) was not executed against a live staging environment in this session; automated security regression tests in `tests/backend/test_phase6_security.py` verify the remediated controls locally.
- Local HTTP (`localhost:8080`) is used for development; production deployments must terminate TLS/HTTPS at a reverse proxy (`CS_COOKIE_SECURE=true`).
