"""Typed tracking interface stubs for Phase 1 edge pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from edge.detection import Detection, DetectionBatch


@dataclass(frozen=True, slots=True)
class Track:
    """Tracked entity state across consecutive frames."""

    track_id: int
    detection: Detection
    vx: float = 0.0
    vy: float = 0.0


@dataclass(frozen=True, slots=True)
class TrackingBatch:
    """Tracked entities associated with a detection batch."""

    camera_id: str
    timestamp_ns: int
    is_simulated: bool
    tracks: tuple[Track, ...]


@runtime_checkable
class Tracker(Protocol):
    """Protocol for multi-object trackers consuming DetectionBatch."""

    def update(self, batch: DetectionBatch) -> TrackingBatch:
        """Update track states from the latest detections."""
        ...


__all__ = ["Track", "Tracker", "TrackingBatch"]
