# Production Security Checklist

Before exposing any Aegis Crowd Safety instance on a public network:

1. [x] **`SEC-007` Remediated**: Responder PWA no longer uses `localStorage`; uses `HttpOnly` session cookies (`credentials: 'include'`) + in-memory token. *(Verified in `test_sec007_httponly_cookie_auth_and_no_pwa_localstorage`.)*
2. [x] **`SEC-008` Remediated**: `PairingTokenStore` prunes expired tokens/sessions; `AEGIS_ALLOWED_PAIRING_HOSTS` validates pairing host. *(Verified in `test_sec008_pairing_prunes_expired_and_enforces_allowed_hosts`.)*
3. [x] **`SEC-009` Remediated**: `backend/pairing.py` checks `Content-Length` and streams bounded chunks up to `MAX_FRAME_BYTES` (10 MiB) before decoding. *(Verified in `test_sec009_bounded_streaming_rejects_oversized_frame_early`.)*
4. [x] **Production Secret Guard**: `AEGIS_ENV=production` rejects `DEV_ONLY_JWT_SECRET_FALLBACK` and disables dev seed users.
5. [x] **Restrictive CORS**: Wildcard `*` CORS is rejected in `production`; configure explicit HTTPS origins in `AEGIS_CORS_ORIGINS`.
6. [x] **Public API Docs Disabled**: `AEGIS_ENABLE_API_DOCS=false` by default in `production`.
7. [x] **Trusted Proxy Handling**: `X-Forwarded-For` is honored only when peer IP is in `AEGIS_TRUSTED_PROXIES`.
8. [ ] **Distributed Rate Limiter**: Configure `AEGIS_VALKEY_URL` pointing to a live TLS Valkey/Upstash instance for multi-worker deployments (currently falls back to in-memory when Valkey is offline).
9. [ ] **Full PostgreSQL CRUD Parity**: Complete remaining 23 methods in `PostgresPostGISRepository` before switching production persistence from SQLite/in-memory to Postgres.
