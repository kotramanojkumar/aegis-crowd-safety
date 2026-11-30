"""Typed detection interface stubs for Phase 1 edge pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from edge.camera_adapters.base import FramePacket


@dataclass(frozen=True, slots=True)
class Detection:
    """Single person/head bounding-box detection in image coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float
    confidence: float
    label: str = "person"


@dataclass(frozen=True, slots=True)
class DetectionBatch:
    """Detections produced from a single in-memory FramePacket."""

    camera_id: str
    timestamp_ns: int
    is_simulated: bool
    detections: tuple[Detection, ...]


@runtime_checkable
class Detector(Protocol):
    """Protocol for edge crowd/person detectors operating on RAM-only frames."""

    def detect(self, frame: FramePacket) -> DetectionBatch:
        """Run detection on an in-memory frame packet."""
        ...


__all__ = ["Detection", "DetectionBatch", "Detector"]
