# Stage 6.10 — API, Observability & Performance Validation Report

**Scope:** `/healthz` resilience without Redis, health/scheduler telemetry truthfulness, API input validation, and measured latency/throughput.  
**Environment:** FastAPI `TestClient`, Uvicorn on `http://127.0.0.1:8080`, Windows 11.

---

## 1. Verification Results
- **`/healthz` without Redis:** Returned **HTTP 200 OK** (`{"status":"ok","service":"crowdsafety-backend","db":"up","redis":"unavailable"}`), mean latency `39.85 ms` across 10 `TestClient` calls.
- **Health & Scheduler Telemetry (`/api/v1/health`):** Exposes real `cpu_percent`, `memory_percent`, `workers[]` (with separated `dropped_frames`, `adaptive_skipped_frames`, `capture_failed_frames`, `stale_frames_dropped`, `queue_overflow_drops`, `scheduler_timeouts`), and `scheduler` (`max_concurrent_inferences`, `active_inferences`, `peak_concurrent_inferences`, `scheduler_timeouts`, `saturation_events`, `saturated`). No hardcoded GPU availability.
- **API Input Validation:** Unauthenticated `/api/v1/cameras` → `401`; malformed JSON → `422`; SQLi login payload → `401`.
- **Frontend Bundle Note:** Production JS chunk `index-633GdVWU.js` is `671.14 kB` (`184.84 kB` gzip); lazy-loading panels is recommended as a future optimization.
- **Verdict:** **PASS**
