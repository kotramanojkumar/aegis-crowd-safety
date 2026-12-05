"""Phase 5.7: Tenant-aware bounded TTL cache with versioning, invalidation, and failure fallback."""
from __future__ import annotations

import threading
import time
from collections import OrderedDict
from typing import Any, Callable


class ScopedTTLCache:
    """Bounded LRU + TTL cache with tenant-aware keys and explicit version invalidation."""

    def __init__(self, max_entries: int = 512, default_ttl_sec: float = 15.0) -> None:
        self.max_entries = max_entries
        self.default_ttl_sec = default_ttl_sec
        self._lock = threading.Lock()
        self._store: OrderedDict[str, tuple[float, int, Any]] = OrderedDict()
        self._versions: dict[str, int] = {}
        self.hits = 0
        self.misses = 0
        self.errors = 0

    @staticmethod
    def make_key(namespace: str, tenant_id: str | None, key: str) -> str:
        t = tenant_id or "platform"
        return f"{namespace}:{t}:{key}"

    def get_version(self, namespace: str, tenant_id: str | None = None) -> int:
        v_key = f"{namespace}:{tenant_id or 'platform'}"
        with self._lock:
            return self._versions.get(v_key, 1)

    def invalidate_namespace(self, namespace: str, tenant_id: str | None = None) -> None:
        v_key = f"{namespace}:{tenant_id or 'platform'}"
        prefix = f"{v_key}:"
        with self._lock:
            self._versions[v_key] = self._versions.get(v_key, 1) + 1
            for k in [k for k in self._store if k.startswith(prefix)]:
                self._store.pop(k, None)

    def get(self, full_key: str, namespace: str, tenant_id: str | None = None) -> Any | None:
        now = time.monotonic()
        ver = self.get_version(namespace, tenant_id)
        with self._lock:
            entry = self._store.get(full_key)
            if not entry:
                self.misses += 1
                return None
            exp, entry_ver, val = entry
            if now > exp or entry_ver != ver:
                self._store.pop(full_key, None)
                self.misses += 1
                return None
            self._store.move_to_end(full_key)
            self.hits += 1
            return val

    def set(self, full_key: str, value: Any, namespace: str, tenant_id: str | None = None, ttl_sec: float | None = None) -> None:
        ttl = self.default_ttl_sec if ttl_sec is None else ttl_sec
        ver = self.get_version(namespace, tenant_id)
        exp = time.monotonic() + ttl
        with self._lock:
            self._store[full_key] = (exp, ver, value)
            self._store.move_to_end(full_key)
            while len(self._store) > self.max_entries:
                self._store.popitem(last=False)

    def get_or_load(
        self,
        namespace: str,
        tenant_id: str | None,
        key: str,
        loader: Callable[[], Any],
        ttl_sec: float | None = None,
    ) -> Any:
        full_key = self.make_key(namespace, tenant_id, key)
        try:
            cached = self.get(full_key, namespace, tenant_id)
            if cached is not None:
                return cached
        except Exception:
            self.errors += 1
        val = loader()
        try:
            self.set(full_key, val, namespace, tenant_id, ttl_sec=ttl_sec)
        except Exception:
            self.errors += 1
        return val

    def stats(self) -> dict:
        with self._lock:
            total = self.hits + self.misses
            return {
                "entries": len(self._store),
                "max_entries": self.max_entries,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate_pct": round((self.hits / total) * 100.0, 1) if total else 0.0,
                "errors": self.errors,
            }


_CACHE = ScopedTTLCache()


def get_cache() -> ScopedTTLCache:
    return _CACHE
