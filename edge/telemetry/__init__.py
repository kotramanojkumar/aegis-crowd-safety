"""Typed telemetry interface stubs for Phase 1 edge pipeline.

Telemetry events carry metadata and aggregate metrics only—never raw frames.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from edge.camera_adapters.base import AdapterHealth, SourceType
from edge.fusion import FusedObservation


@dataclass(frozen=True, slots=True)
class TelemetryEvent:
    """Metadata-only telemetry payload emitted to the backend."""

    camera_id: str
    source_type: SourceType
    is_simulated: bool
    timestamp_ns: int
    health: AdapterHealth
    observation: FusedObservation | None = None


@runtime_checkable
class TelemetryPublisher(Protocol):
    """Protocol for publishing metadata-only telemetry events."""

    def publish(self, event: TelemetryEvent) -> None:
        """Publish a telemetry event without any raw frame bytes."""
        ...


__all__ = ["TelemetryEvent", "TelemetryPublisher"]
