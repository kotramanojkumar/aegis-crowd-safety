"""Phase 5.8: Request correlation IDs, API latency percentiles, and non-PII error tracking."""
from __future__ import annotations

import threading
import time
import uuid
from collections import deque
from datetime import datetime, timezone

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response


class ObservabilityTracker:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latencies_ms: deque[float] = deque(maxlen=500)
        self._total_requests = 0
        self._error_requests = 0
        self._recent_errors: deque[dict] = deque(maxlen=30)

    def record(self, method: str, path: str, status_code: int, latency_ms: float, request_id: str) -> None:
        with self._lock:
            self._total_requests += 1
            self._latencies_ms.append(latency_ms)
            if status_code >= 500:
                self._error_requests += 1
                self._recent_errors.append(
                    {
                        "timestamp": datetime.now(timezone.utc).isoformat(),
                        "request_id": request_id,
                        "method": method,
                        "path": path,
                        "status_code": status_code,
                    }
                )

    def summary(self) -> dict:
        with self._lock:
            lats = sorted(self._latencies_ms)
            n = len(lats)
            p50 = round(lats[int(0.50 * (n - 1))], 2) if n else 0.0
            p95 = round(lats[int(0.95 * (n - 1))], 2) if n else 0.0
            p99 = round(lats[int(0.99 * (n - 1))], 2) if n else 0.0
            err_rate = round((self._error_requests / self._total_requests) * 100.0, 2) if self._total_requests else 0.0
            return {
                "total_requests": self._total_requests,
                "server_error_count": self._error_requests,
                "error_rate_pct": err_rate,
                "latency_p50_ms": p50,
                "latency_p95_ms": p95,
                "latency_p99_ms": p99,
                "recent_errors": list(self._recent_errors),
            }


_OBS = ObservabilityTracker()


def get_observability() -> ObservabilityTracker:
    return _OBS


class CorrelationAndMetricsMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        t0 = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        response.headers["X-Request-ID"] = req_id
        _OBS.record(request.method, request.url.path, response.status_code, elapsed_ms, req_id)
        return response
