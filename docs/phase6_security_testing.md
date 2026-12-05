# Phase 6: Security Testing Report

## 1. Automated Security & Reliability Test Suite (`tests/backend/test_phase6_security.py`)
Covers:
- Token revocation on `/api/v1/auth/logout` (revoked bearer token immediately returns `401`).
- Account deactivation enforcement (deactivated user token rejected with `401`).
- HTTP security headers (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Cache-Control: no-store`).
- Request payload size cap (`413` on oversized `Content-Length`).
- SecurityMonitor alert generation on repeated `401` / `403` bursts.
- SQL injection payload resistance on search/filter endpoints (`/api/v1/incidents?q=...`).
- SQLite online backup, SHA-256 verification, tamper rejection, and restore (`backend/app/backup.py`).

## 2. Combined Regression & Security Coverage
- Authentication & rate limiting: `tests/backend/test_auth_and_health.py`
- Path traversal & mobile token isolation: `tests/backend/test_security_checklist.py`
- RBAC & cross-tenant/cross-venue isolation: `tests/backend/test_rbac_multi_venue.py`
- PWA assignment scoping & offline sync conflicts: `tests/backend/test_responder_pwa.py`
- WebSocket cross-venue rejection: `tests/backend/test_phase5_infra.py`
