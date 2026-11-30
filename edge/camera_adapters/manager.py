"""Bounded RAM frame queues and multi-camera stream monitoring."""

from __future__ import annotations

import logging
import threading
from collections import deque
from dataclasses import dataclass

from edge.camera_adapters.base import AdapterHealth, CameraAdapter, FramePacket

_LOGGER = logging.getLogger(__name__)


class BoundedFrameQueue:
    """Thread-safe drop-oldest bounded queue for RAM-only FramePackets."""

    def __init__(self, maxlen: int = 4) -> None:
        if maxlen < 1:
            raise ValueError("maxlen must be >= 1")
        self._queue: deque[FramePacket] = deque(maxlen=maxlen)
        self._maxlen = maxlen
        self._lock = threading.Lock()
        self._dropped_frames = 0

    @property
    def maxlen(self) -> int:
        """Maximum number of frames retained in memory."""
        return self._maxlen

    @property
    def dropped_frames(self) -> int:
        """Total number of oldest frames evicted due to queue saturation."""
        with self._lock:
            return self._dropped_frames

    def push(self, packet: FramePacket) -> None:
        """Push a frame packet, dropping the oldest buffered frame if full."""
        with self._lock:
            if len(self._queue) >= self._maxlen:
                self._dropped_frames += 1
            self._queue.append(packet)

    def pop(self) -> FramePacket | None:
        """Pop the oldest buffered frame packet, or None if empty."""
        with self._lock:
            if not self._queue:
                return None
            return self._queue.popleft()

    def pop_latest(self) -> FramePacket | None:
        """Pop the newest buffered frame packet and discard older ones."""
        with self._lock:
            if not self._queue:
                return None
            latest = self._queue.pop()
            self._dropped_frames += len(self._queue)
            self._queue.clear()
            return latest

    def drain(self) -> list[FramePacket]:
        """Pop and return all buffered frame packets in FIFO order."""
        with self._lock:
            items = list(self._queue)
            self._queue.clear()
            return items

    def clear(self) -> None:
        """Discard all buffered frames."""
        with self._lock:
            self._queue.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._queue)


@dataclass(slots=True)
class _ManagedStream:
    camera_id: str
    adapter: CameraAdapter
    queue: BoundedFrameQueue
    last_monitor_error: str | None = None


class CameraStreamMonitor:
    """Manages multiple CameraAdapters, polling frames into bounded queues."""

    def __init__(
        self,
        queue_maxlen: int = 4,
        poll_interval_s: float = 0.05,
    ) -> None:
        if queue_maxlen < 1:
            raise ValueError("queue_maxlen must be >= 1")
        if poll_interval_s <= 0:
            raise ValueError("poll_interval_s must be positive")

        self._queue_maxlen = queue_maxlen
        self._poll_interval_s = poll_interval_s
        self._lock = threading.Lock()
        self._streams: dict[str, _ManagedStream] = {}
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def register(
        self,
        camera_id: str,
        adapter: CameraAdapter,
        queue_maxlen: int | None = None,
    ) -> BoundedFrameQueue:
        """Register a camera adapter and create its bounded RAM queue."""
        if not camera_id:
            raise ValueError("camera_id must be a non-empty string")
        maxlen = self._queue_maxlen if queue_maxlen is None else queue_maxlen
        queue = BoundedFrameQueue(maxlen=maxlen)

        with self._lock:
            if camera_id in self._streams:
                raise ValueError(f"Camera {camera_id!r} is already registered")
            self._streams[camera_id] = _ManagedStream(
                camera_id=camera_id,
                adapter=adapter,
                queue=queue,
            )
        return queue

    def unregister(self, camera_id: str) -> None:
        """Unregister and close a camera adapter."""
        with self._lock:
            stream = self._streams.pop(camera_id, None)
        if stream is not None:
            try:
                stream.adapter.close()
            except Exception as exc:
                _LOGGER.warning("Error closing camera %s: %s", camera_id, exc)

    def get_queue(self, camera_id: str) -> BoundedFrameQueue:
        """Return the BoundedFrameQueue for a registered camera."""
        with self._lock:
            stream = self._streams.get(camera_id)
        if stream is None:
            raise KeyError(f"Unknown camera_id: {camera_id!r}")
        return stream.queue

    def open_all(self) -> dict[str, str | None]:
        """Open all registered adapters; returns per-camera error message or None."""
        with self._lock:
            streams = list(self._streams.values())

        results: dict[str, str | None] = {}
        for stream in streams:
            try:
                stream.adapter.open()
                stream.last_monitor_error = None
                results[stream.camera_id] = None
            except Exception as exc:
                stream.last_monitor_error = str(exc)
                results[stream.camera_id] = str(exc)
                _LOGGER.warning(
                    "Failed to open camera %s: %s", stream.camera_id, exc
                )
        return results

    def close_all(self) -> None:
        """Close all registered adapters."""
        with self._lock:
            streams = list(self._streams.values())
        for stream in streams:
            try:
                stream.adapter.close()
            except Exception as exc:
                _LOGGER.warning(
                    "Failed to close camera %s: %s", stream.camera_id, exc
                )

    def _reconnect_stream(self, stream: _ManagedStream) -> None:
        try:
            stream.adapter.close()
        except Exception:
            pass
        try:
            stream.adapter.open()
            stream.last_monitor_error = None
        except Exception as exc:
            stream.last_monitor_error = str(exc)
            _LOGGER.warning(
                "Reconnect failed for camera %s: %s", stream.camera_id, exc
            )

    def poll_once(self) -> dict[str, FramePacket | None]:
        """Poll each registered adapter once and push available frames to its queue."""
        with self._lock:
            streams = list(self._streams.values())

        polled: dict[str, FramePacket | None] = {}
        for stream in streams:
            packet: FramePacket | None = None
            try:
                packet = stream.adapter.read_frame()
                stream.last_monitor_error = None
            except Exception as exc:
                stream.last_monitor_error = str(exc)
                _LOGGER.warning(
                    "Read error on camera %s; attempting reconnect: %s",
                    stream.camera_id,
                    exc,
                )
                self._reconnect_stream(stream)

            if packet is not None:
                stream.queue.push(packet)
            polled[stream.camera_id] = packet
        return polled

    def health_snapshot(self) -> dict[str, AdapterHealth]:
        """Return the latest AdapterHealth for every registered camera."""
        with self._lock:
            streams = list(self._streams.values())

        snapshots: dict[str, AdapterHealth] = {}
        for stream in streams:
            try:
                snapshots[stream.camera_id] = stream.adapter.health()
            except Exception as exc:
                snapshots[stream.camera_id] = AdapterHealth(
                    status="ERROR",
                    fps=0.0,
                    latency_ms=0.0,
                    last_error=stream.last_monitor_error or str(exc),
                    is_simulated=False,
                )
        return snapshots

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            self.poll_once()
            self._stop_event.wait(self._poll_interval_s)

    def start(self) -> None:
        """Open adapters and start the background polling thread."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self.open_all()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="camera-stream-monitor",
                daemon=True,
            )
            self._thread.start()

    def stop(self, timeout_s: float = 2.0) -> None:
        """Stop background polling and close all registered adapters."""
        self._stop_event.set()
        with self._lock:
            thread = self._thread
            self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout_s)
        self.close_all()
