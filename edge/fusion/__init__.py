"""Typed multi-camera fusion interface stubs for Phase 1 edge pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, Sequence, runtime_checkable

from edge.density import DensityEstimate


@dataclass(frozen=True, slots=True)
class FusedObservation:
    """Fused zone-level crowd state aggregated across camera feeds."""

    zone_id: str
    timestamp_ns: int
    is_simulated: bool
    total_count: int
    max_density_per_sqm: float
    contributing_cameras: tuple[str, ...]


@runtime_checkable
class SensorFusion(Protocol):
    """Protocol for fusing per-camera density estimates into zone metrics."""

    def fuse(
        self, zone_id: str, estimates: Sequence[DensityEstimate]
    ) -> FusedObservation:
        """Fuse multiple camera density estimates into a zone observation."""
        ...


__all__ = ["FusedObservation", "SensorFusion"]
