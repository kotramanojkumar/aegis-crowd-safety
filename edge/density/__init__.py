"""Typed crowd density interface stubs for Phase 1 edge pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from edge.tracking import TrackingBatch


@dataclass(frozen=True, slots=True)
class DensityEstimate:
    """Estimated crowd count and density metrics for a camera zone."""

    camera_id: str
    timestamp_ns: int
    is_simulated: bool
    head_count: int
    density_per_sqm: float


@runtime_checkable
class DensityEstimator(Protocol):
    """Protocol for estimating crowd density from tracked observations."""

    def estimate(self, tracking_batch: TrackingBatch) -> DensityEstimate:
        """Compute density estimate from tracked entities."""
        ...


__all__ = ["DensityEstimate", "DensityEstimator"]
