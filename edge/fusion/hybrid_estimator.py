"""1D Kalman hybrid occupancy estimator fusing tripwire flow and density snapshots."""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal

CorrectionSource = Literal["tripwire_flow", "density_snapshot"]


@dataclass(frozen=True, slots=True)
class HybridOccupancyResult:
    """Fused occupancy estimate with 95% confidence bounds and source tracking."""

    estimate: float
    uncertainty_low: float
    uncertainty_high: float
    variance: float
    correction_source: CorrectionSource
    timestamp_ns: int


class HybridOccupancyEstimator:
    """1D Kalman filter fusing signed tripwire flow with periodic density snapshots."""

    def __init__(
        self,
        *,
        initial_estimate: float = 0.0,
        initial_variance: float = 1.0,
        process_noise_q: float = 0.5,
        measurement_noise_r: float = 4.0,
    ) -> None:
        if initial_estimate < 0.0:
            raise ValueError("initial_estimate must be >= 0")
        if initial_variance <= 0.0:
            raise ValueError("initial_variance must be > 0")
        if process_noise_q <= 0.0:
            raise ValueError("process_noise_q must be > 0")
        if measurement_noise_r <= 0.0:
            raise ValueError("measurement_noise_r must be > 0")

        self._x = float(initial_estimate)
        self._p = float(initial_variance)
        self._q = float(process_noise_q)
        self._r = float(measurement_noise_r)
        self._last_correction_source: CorrectionSource = "tripwire_flow"
        self._last_timestamp_ns: int = 0

    @property
    def estimate(self) -> float:
        return self._x

    @property
    def variance(self) -> float:
        return self._p

    @property
    def last_correction_source(self) -> CorrectionSource:
        return self._last_correction_source

    def _build_result(self, timestamp_ns: int) -> HybridOccupancyResult:
        sigma = math.sqrt(max(0.0, self._p))
        margin = 1.96 * sigma
        return HybridOccupancyResult(
            estimate=self._x,
            uncertainty_low=max(0.0, self._x - margin),
            uncertainty_high=self._x + margin,
            variance=self._p,
            correction_source=self._last_correction_source,
            timestamp_ns=timestamp_ns,
        )

    def predict_flow(
        self,
        in_delta: int,
        out_delta: int,
        *,
        timestamp_ns: int = 0,
    ) -> HybridOccupancyResult:
        """Advance state using signed tripwire flow delta_flow = in_delta - out_delta."""
        delta_flow = float(int(in_delta) - int(out_delta))
        self._x = max(0.0, self._x + delta_flow)
        self._p = self._p + self._q
        self._last_correction_source = "tripwire_flow"
        self._last_timestamp_ns = int(timestamp_ns)
        return self._build_result(self._last_timestamp_ns)

    def update_density(
        self,
        z_t: float,
        *,
        timestamp_ns: int = 0,
    ) -> HybridOccupancyResult:
        """Correct state using a periodic density-map snapshot measurement z_t."""
        measurement = max(0.0, float(z_t))
        innovation = measurement - self._x
        innovation_cov = self._p + self._r
        kalman_gain = self._p / innovation_cov

        self._x = max(0.0, self._x + kalman_gain * innovation)
        self._p = max(1e-9, (1.0 - kalman_gain) * self._p)
        self._last_correction_source = "density_snapshot"
        self._last_timestamp_ns = int(timestamp_ns)
        return self._build_result(self._last_timestamp_ns)

    def step(
        self,
        *,
        in_delta: int = 0,
        out_delta: int = 0,
        density_snapshot: float | None = None,
        timestamp_ns: int = 0,
    ) -> HybridOccupancyResult:
        """Run tripwire flow prediction and optional density snapshot update."""
        result = self.predict_flow(in_delta, out_delta, timestamp_ns=timestamp_ns)
        if density_snapshot is not None:
            result = self.update_density(density_snapshot, timestamp_ns=timestamp_ns)
        return result


__all__ = [
    "CorrectionSource",
    "HybridOccupancyEstimator",
    "HybridOccupancyResult",
]
