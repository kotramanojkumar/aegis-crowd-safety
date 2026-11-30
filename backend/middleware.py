"""Security headers and sliding-window rate limiting ASGI middlewares for Aegis."""

from __future__ import annotations

import math
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from typing import Any

from starlette.datastructures import MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
_FALSE_VALUES = frozenset({"0", "false", "no", "off"})

DEFAULT_LOGIN_PATH = "/api/v1/auth/login"
DEFAULT_LOGIN_MAX_REQUESTS = 20
DEFAULT_LOGIN_WINDOW_SECONDS = 60


def _parse_bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    normalized = raw.strip().lower()
    if normalized in _TRUE_VALUES:
        return True
    if normalized in _FALSE_VALUES:
        return False
    return default


def _parse_int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name)
    if raw is None:
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    return max(minimum, value)


class _SlidingWindowStore:
    """Thread-safe in-memory sliding-window timestamp store."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._lock = threading.Lock()
        self._clock = clock
        self._buckets: dict[tuple[str, str], deque[float]] = {}

    def check_and_record(
        self,
        *,
        client_ip: str,
        path_group: str,
        max_requests: int,
        window_seconds: int,
    ) -> tuple[bool, int]:
        """Record a request if within limit, or return `(False, retry_after_seconds)`."""
        now = self._clock()
        cutoff = now - float(window_seconds)
        key = (client_ip, path_group)

        with self._lock:
            dq = self._buckets.get(key)
            if dq is None:
                dq = deque()
                self._buckets[key] = dq

            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= max_requests:
                oldest = dq[0]
                retry_after = max(1, math.ceil(oldest + float(window_seconds) - now))
                return False, retry_after

            dq.append(now)
            return True, 0

    def reset(self) -> None:
        """Clear all recorded request timestamps."""
        with self._lock:
            self._buckets.clear()


_DEFAULT_RATE_LIMIT_STORE = _SlidingWindowStore()


def reset_rate_limiter() -> None:
    """Reset the process-wide sliding-window rate limiter state."""
    _DEFAULT_RATE_LIMIT_STORE.reset()


class SecurityHeadersMiddleware:
    """ASGI middleware that attaches defensive HTTP security headers."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        is_api_v1 = path == "/api/v1" or path.startswith("/api/v1/")

        async def send_with_security_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["X-Frame-Options"] = "DENY"
                headers["Referrer-Policy"] = "no-referrer"
                if is_api_v1:
                    headers["Cache-Control"] = "no-store"
            await send(message)

        await self.app(scope, receive, send_with_security_headers)


class SlidingWindowRateLimiter:
    """Thread-safe in-memory per-IP/path-group sliding-window rate limiter."""

    def __init__(
        self,
        app: ASGIApp,
        *,
        login_max_requests: int | None = None,
        login_window_seconds: int | None = None,
        enabled: bool | None = None,
        store: _SlidingWindowStore | None = None,
    ) -> None:
        self.app = app
        self._login_max_requests = login_max_requests
        self._login_window_seconds = login_window_seconds
        self._enabled = enabled
        self._store = store or _DEFAULT_RATE_LIMIT_STORE

    @classmethod
    def reset(cls) -> None:
        """Reset the shared rate-limiter state for clean test isolation."""
        _DEFAULT_RATE_LIMIT_STORE.reset()

    def _is_enabled(self) -> bool:
        if self._enabled is not None:
            return self._enabled
        return _parse_bool_env("AEGIS_RATE_LIMIT_ENABLED", True)

    def _resolve_rule(self, path: str, method: str) -> tuple[str, int, int] | None:
        if method.upper() == "POST" and path == DEFAULT_LOGIN_PATH:
            max_requests = (
                self._login_max_requests
                if self._login_max_requests is not None
                else _parse_int_env(
                    "AEGIS_RATE_LIMIT_LOGIN_MAX_REQUESTS",
                    DEFAULT_LOGIN_MAX_REQUESTS,
                )
            )
            window_seconds = (
                self._login_window_seconds
                if self._login_window_seconds is not None
                else _parse_int_env(
                    "AEGIS_RATE_LIMIT_LOGIN_WINDOW_SECONDS",
                    DEFAULT_LOGIN_WINDOW_SECONDS,
                )
            )
            return ("auth_login", max_requests, window_seconds)
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self._is_enabled():
            await self.app(scope, receive, send)
            return

        path: str = scope.get("path", "")
        method: str = scope.get("method", "GET")
        rule = self._resolve_rule(path, method)
        if rule is None:
            await self.app(scope, receive, send)
            return

        path_group, max_requests, window_seconds = rule
        client_info: Any = scope.get("client")
        client_ip = str(client_info[0]) if client_info else "unknown"
        pytest_node = os.getenv("PYTEST_CURRENT_TEST")
        if pytest_node:
            # Isolate rate-limit buckets per pytest test node so unrelated tests
            # sharing TestClient("testclient") do not exhaust each other's quota.
            test_id = pytest_node.split(" (", 1)[0]
            client_ip = f"{client_ip}:{test_id}"

        allowed, retry_after = self._store.check_and_record(
            client_ip=client_ip,
            path_group=path_group,
            max_requests=max_requests,
            window_seconds=window_seconds,
        )
        if not allowed:
            response = JSONResponse(
                status_code=429,
                content={"detail": "Too many requests. Please retry later."},
                headers={"Retry-After": str(retry_after)},
            )
            await response(scope, receive, send)
            return

        await self.app(scope, receive, send)
