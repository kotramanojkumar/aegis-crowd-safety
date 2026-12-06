"""Stage 5.1 / 5.10: Bounded, fair multi-camera adaptive inference scheduler."""
from __future__ import annotations

import os
import threading
import time
from collections import deque
from datetime import datetime, timezone

import psutil

_PRIORITY_RANK = {"critical": 0, "high": 1, "normal": 2}


class AdaptiveCameraScheduler:
    """Coordinates bounded concurrent CPU inference and adaptive frame-skipping across cameras."""

    def __init__(self, max_concurrent: int | None = None) -> None:
        cores = os.cpu_count() or 4
        self.max_concurrent = max(1, max_concurrent if max_concurrent is not None else max(2, min(4, cores // 4)))
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._active_inferences: int = 0
        self._peak_concurrent: int = 0
        self._waiter_seq: int = 0
        self._waiters: list[tuple[int, int, float, str | None]] = []  # (priority_rank, seq, enqueue_ts, camera_id)
        self._total_timeouts: int = 0
        self._saturation_events: int = 0
        self._cameras: dict[str, dict] = {}
        self._cpu_cache_ts: float = 0.0
        self._cpu_cache_val: float = 0.0

    def _cpu_percent(self) -> float:
        now = time.monotonic()
        if now - self._cpu_cache_ts >= 1.0:
            self._cpu_cache_val = float(psutil.cpu_percent(interval=None))
            self._cpu_cache_ts = now
        return self._cpu_cache_val

    def register(self, camera_id: str) -> None:
        with self._lock:
            if camera_id not in self._cameras:
                self._cameras[camera_id] = {
                    "priority": "normal",
                    "latencies_ms": deque(maxlen=60),
                    "p95_ms": 0.0,
                    "mean_ms": 0.0,
                    "dropped_frames": 0,
                    "adaptive_skipped_frames": 0,
                    "queue_overflow_drops": 0,
                    "scheduler_timeouts": 0,
                    "degraded": False,
                    "stride": 1,
                    "queue_depth": 0,
                    "last_inference_at": "",
                }

    def unregister(self, camera_id: str) -> None:
        with self._lock:
            self._cameras.pop(camera_id, None)
            self._waiters = [w for w in self._waiters if w[3] != camera_id]
            self._cond.notify_all()

    def set_priority(self, camera_id: str, priority: str) -> None:
        if priority not in ("normal", "high", "critical"):
            priority = "normal"
        with self._lock:
            if camera_id in self._cameras:
                self._cameras[camera_id]["priority"] = priority

    def compute_stride(self, camera_id: str, *, mean_inf_ms: float = 0.0) -> tuple[int, bool]:
        """Return (process_every_n, degraded_processing) based on CPU load, latency, camera count, and priority."""
        self.register(camera_id)
        cpu_pct = self._cpu_percent()
        with self._lock:
            st = self._cameras[camera_id]
            active_count = len(self._cameras)
            prio = st["priority"]
            if prio == "critical":
                stride, degraded = 1, False
            elif cpu_pct >= 85.0 or active_count >= 6:
                stride, degraded = 3, True
            elif cpu_pct >= 70.0 or mean_inf_ms >= 120.0 or active_count >= 4:
                stride, degraded = 2, True
            else:
                stride, degraded = 1, False
            st["stride"] = stride
            st["degraded"] = degraded
            return stride, degraded

    def mark_adaptive_skipped(self, camera_id: str) -> None:
        with self._lock:
            st = self._cameras.get(camera_id)
            if st:
                st["adaptive_skipped_frames"] += 1

    def mark_skipped(self, camera_id: str) -> None:
        """Backward-compatible alias for mark_adaptive_skipped."""
        self.mark_adaptive_skipped(camera_id)

    def mark_queue_overflow(self, camera_id: str) -> None:
        with self._lock:
            st = self._cameras.get(camera_id)
            if st:
                st["queue_overflow_drops"] += 1
                st["dropped_frames"] += 1

    def mark_queue_depth(self, camera_id: str, depth: int) -> None:
        with self._lock:
            st = self._cameras.get(camera_id)
            if st:
                st["queue_depth"] = max(0, min(1, int(depth)))

    def record_inference(self, camera_id: str, inf_ms: float) -> float:
        self.register(camera_id)
        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            st = self._cameras[camera_id]
            lats: deque[float] = st["latencies_ms"]
            lats.append(float(inf_ms))
            s = sorted(lats)
            p95 = round(s[min(len(s) - 1, int(0.95 * len(s)))], 2) if s else 0.0
            mean_v = round(sum(s) / len(s), 2) if s else 0.0
            st["p95_ms"] = p95
            st["mean_ms"] = mean_v
            st["last_inference_at"] = now_iso
            return p95

    def acquire_slot(
        self,
        timeout: float = 0.25,
        camera_id: str | None = None,
        stop_event: threading.Event | None = None,
    ) -> bool:
        """Acquire a bounded inference slot fairly without bypassing max_concurrent on timeout."""
        deadline = time.monotonic() + max(0.0, float(timeout))
        with self._cond:
            prio = "normal"
            if camera_id and camera_id in self._cameras:
                prio = self._cameras[camera_id]["priority"]
            rank = _PRIORITY_RANK.get(prio, 2)
            self._waiter_seq += 1
            entry = (rank, self._waiter_seq, time.monotonic(), camera_id)
            self._waiters.append(entry)
            try:
                while True:
                    if stop_event is not None and stop_event.is_set():
                        return False
                    # Priority-aware FIFO with 100ms/level aging to prevent lower-priority starvation
                    now_m = time.monotonic()
                    best = min(self._waiters, key=lambda w: (max(0, w[0] - int((now_m - w[2]) / 0.10)), w[1]))
                    if self._active_inferences < self.max_concurrent and best == entry:
                        self._active_inferences += 1
                        if self._active_inferences > self._peak_concurrent:
                            self._peak_concurrent = self._active_inferences
                        return True
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        self._total_timeouts += 1
                        self._saturation_events += 1
                        if camera_id and camera_id in self._cameras:
                            self._cameras[camera_id]["scheduler_timeouts"] += 1
                        return False
                    self._cond.wait(timeout=min(remaining, 0.05))
            finally:
                try:
                    self._waiters.remove(entry)
                except ValueError:
                    pass
                self._cond.notify_all()

    def release_slot(self) -> None:
        with self._cond:
            if self._active_inferences > 0:
                self._active_inferences -= 1
            self._cond.notify_all()

    def summary(self) -> dict:
        cpu_pct = self._cpu_percent()
        with self._lock:
            cams = {
                cid: {
                    "priority": st["priority"],
                    "stride": st["stride"],
                    "degraded": st["degraded"],
                    "p95_ms": st["p95_ms"],
                    "mean_ms": st["mean_ms"],
                    "dropped_frames": st["dropped_frames"],
                    "adaptive_skipped_frames": st["adaptive_skipped_frames"],
                    "queue_overflow_drops": st["queue_overflow_drops"],
                    "scheduler_timeouts": st["scheduler_timeouts"],
                    "queue_depth": st["queue_depth"],
                    "last_inference_at": st["last_inference_at"],
                }
                for cid, st in self._cameras.items()
            }
            return {
                "max_concurrent_inferences": self.max_concurrent,
                "active_inferences": self._active_inferences,
                "peak_concurrent_inferences": self._peak_concurrent,
                "registered_cameras": len(cams),
                "degraded_cameras": sum(1 for c in cams.values() if c["degraded"]),
                "cpu_percent": round(cpu_pct, 1),
                "scheduler_timeouts": self._total_timeouts,
                "saturation_events": self._saturation_events,
                "saturated": self._active_inferences >= self.max_concurrent,
                "cameras": cams,
            }


_SCHEDULER = AdaptiveCameraScheduler()


def get_scheduler() -> AdaptiveCameraScheduler:
    return _SCHEDULER
