"""Phase 6.3 & 6.8: Security Response Headers, Request Size Limits, and Security Anomaly Monitor."""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

MAX_BODY_BYTES = 15 * 1024 * 1024  # 15 MB safety limit


class SecurityMonitor:
    """Detects repeated 401/403 spikes and surfaces actionable non-PII security alerts."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._auth_failures: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=50))
        self._forbiddens: dict[str, deque[float]] = defaultdict(lambda: deque(maxlen=50))
        self._alerts: deque[dict] = deque(maxlen=30)

    def record_status(self, client_ip: str, path: str, status_code: int) -> None:
        now = time.monotonic()
        cutoff = now - 60.0
        with self._lock:
            if status_code == 401 and path.startswith("/api/"):
                q = self._auth_failures[client_ip]
                q.append(now)
                recent = [t for t in q if t > cutoff]
                if len(recent) == 5:
                    self._alerts.append(
                        {
                            "type": "repeated_auth_failures",
                            "client_ip": client_ip,
                            "path": path,
                            "count_60s": len(recent),
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                    )
            elif status_code == 403 and path.startswith("/api/"):
                q = self._forbiddens[client_ip]
                q.append(now)
                recent = [t for t in q if t > cutoff]
                if len(recent) == 5:
                    self._alerts.append(
                        {
                            "type": "unauthorized_access_spike",
                            "client_ip": client_ip,
                            "path": path,
                            "count_60s": len(recent),
                            "timestamp": datetime.now(timezone.utc).isoformat(),
                        }
                    )

    def summary(self) -> dict:
        with self._lock:
            return {
                "active_alerts": len(self._alerts),
                "recent_alerts": list(self._alerts)[-10:],
            }


_SEC_MONITOR = SecurityMonitor()


def get_security_monitor() -> SecurityMonitor:
    return _SEC_MONITOR


class SecurityHeadersAndLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        cl = request.headers.get("content-length")
        if cl and cl.isdigit() and int(cl) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "Request payload exceeds 15 MB limit"}, status_code=413)

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(self), microphone=(), geolocation=()"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"

        ip = request.client.host if request.client else "unknown"
        _SEC_MONITOR.record_status(ip, request.url.path, response.status_code)
        return response
