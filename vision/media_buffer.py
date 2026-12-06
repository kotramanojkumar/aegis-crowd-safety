"""In-memory circular frame buffer (zero persistent snapshot/clip storage)."""
from __future__ import annotations

import threading
from collections import deque
from pathlib import Path

import numpy as np


class FrameRingBuffer:
    """Bounded in-memory circular buffer for recent camera frames (no disk persistence)."""

    def __init__(self, maxlen: int = 90) -> None:
        self._buf: deque[np.ndarray] = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def push(self, frame: np.ndarray) -> None:
        with self._lock:
            self._buf.append(frame.copy())

    def clear(self) -> None:
        """Release all buffered frames from memory."""
        with self._lock:
            self._buf.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._buf)

    def snapshot_and_clip(
        self,
        media_dir: str | Path,
        *,
        blur_boxes: list[tuple[int, int, int, int]] | None = None,
        fps: float = 10.0,
    ) -> tuple[str, str]:
        """Privacy-enforced no-op: snapshots and clips are never written to disk."""
        return "", ""
