"""In-memory circular frame buffer and snapshot/clip persistence."""
from __future__ import annotations

import threading
import uuid
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np


class FrameRingBuffer:
    """Stores the most recent N frames for pre-event clip and snapshot export."""

    def __init__(self, maxlen: int = 90) -> None:
        self._buf: deque[np.ndarray] = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def push(self, frame: np.ndarray) -> None:
        with self._lock:
            self._buf.append(frame.copy())

    def snapshot_and_clip(
        self,
        media_dir: str | Path,
        *,
        blur_boxes: list[tuple[int, int, int, int]] | None = None,
        fps: float = 10.0,
    ) -> tuple[str, str]:
        with self._lock:
            frames = list(self._buf)
        if not frames:
            return "", ""

        base = Path(media_dir)
        date_prefix = datetime.now(timezone.utc).strftime("%Y/%m/%d")
        snap_rel = f"snapshots/{date_prefix}/{uuid.uuid4().hex[:12]}.jpg"
        clip_rel = f"clips/{date_prefix}/{uuid.uuid4().hex[:12]}.mp4"

        snap_path = base / snap_rel
        clip_path = base / clip_rel
        snap_path.parent.mkdir(parents=True, exist_ok=True)
        clip_path.parent.mkdir(parents=True, exist_ok=True)

        latest = frames[-1].copy()
        if blur_boxes:
            h_img, w_img = latest.shape[:2]
            for x1, y1, x2, y2 in blur_boxes:
                h = max(1, y2 - y1)
                hy1, hy2 = max(0, y1), min(h_img, y1 + int(h * 0.35))
                hx1, hx2 = max(0, x1), min(w_img, x2)
                if hx2 > hx1 and hy2 > hy1:
                    latest[hy1:hy2, hx1:hx2] = cv2.GaussianBlur(latest[hy1:hy2, hx1:hx2], (23, 23), 15)

        cv2.imwrite(str(snap_path), latest, [int(cv2.IMWRITE_JPEG_QUALITY), 85])

        h_f, w_f = latest.shape[:2]
        writer = cv2.VideoWriter(str(clip_path), cv2.VideoWriter_fourcc(*"mp4v"), max(1.0, fps), (w_f, h_f))
        for f in frames[-45:]:
            writer.write(f)
        writer.release()

        return snap_rel, clip_rel
