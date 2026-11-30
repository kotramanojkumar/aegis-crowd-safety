"""Regime-adaptive controller switching between SPARSE and DENSE inference."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

RegimeType = Literal["SPARSE", "DENSE"]


@dataclass(frozen=True, slots=True)
class RegimeTransition:
    """Recorded regime switch event for audit and telemetry."""

    from_regime: RegimeType
    to_regime: RegimeType
    reason: str
    density_p_m2: float
    inference_ms: float | None
    timestamp_ns: int


class RegimeAdaptiveController:
    """Hysteresis controller switching between SPARSE (YOLOX+ByteTrack) and DENSE (DM-Count)."""

    def __init__(
        self,
        *,
        theta_high: float = 0.72,
        theta_low: float = 0.43,
        frame_budget_ms: float = 100.0,
        window_up: int = 3,
        window_down: int = 5,
        initial_regime: RegimeType = "SPARSE",
    ) -> None:
        if theta_low < 0.0:
            raise ValueError("theta_low must be >= 0")
        if theta_low >= theta_high:
            raise ValueError("theta_low must be strictly less than theta_high")
        if frame_budget_ms <= 0.0:
            raise ValueError("frame_budget_ms must be > 0")
        if window_up < 1 or window_down < 1:
            raise ValueError("window_up and window_down must be >= 1")
        if initial_regime not in ("SPARSE", "DENSE"):
            raise ValueError(f"Unsupported initial_regime: {initial_regime!r}")

        self._theta_high = float(theta_high)
        self._theta_low = float(theta_low)
        self._frame_budget_ms = float(frame_budget_ms)
        self._window_up = int(window_up)
        self._window_down = int(window_down)
        self._current_regime: RegimeType = initial_regime
        self._up_streak = 0
        self._down_streak = 0
        self._transition_history: list[RegimeTransition] = []

    @property
    def current_regime(self) -> RegimeType:
        return self._current_regime

    @property
    def transition_history(self) -> tuple[RegimeTransition, ...]:
        return tuple(self._transition_history)

    @property
    def theta_high(self) -> float:
        return self._theta_high

    @property
    def theta_low(self) -> float:
        return self._theta_low

    @property
    def frame_budget_ms(self) -> float:
        return self._frame_budget_ms

    def update(
        self,
        density_p_m2: float,
        *,
        inference_ms: float | None = None,
        timestamp_ns: int = 0,
    ) -> RegimeType:
        """Evaluate current density and latency with hysteresis; return active regime."""
        density = float(density_p_m2)
        over_budget = (
            inference_ms is not None and float(inference_ms) > self._frame_budget_ms
        )

        if self._current_regime == "SPARSE":
            if density >= self._theta_high or over_budget:
                self._up_streak += 1
                if self._up_streak >= self._window_up:
                    reason = (
                        "density_above_theta_high"
                        if density >= self._theta_high
                        else "frame_budget_exceeded"
                    )
                    self._transition_history.append(
                        RegimeTransition(
                            from_regime="SPARSE",
                            to_regime="DENSE",
                            reason=reason,
                            density_p_m2=density,
                            inference_ms=inference_ms,
                            timestamp_ns=int(timestamp_ns),
                        )
                    )
                    self._current_regime = "DENSE"
                    self._up_streak = 0
                    self._down_streak = 0
            else:
                self._up_streak = 0
        else:
            if density <= self._theta_low and not over_budget:
                self._down_streak += 1
                if self._down_streak >= self._window_down:
                    self._transition_history.append(
                        RegimeTransition(
                            from_regime="DENSE",
                            to_regime="SPARSE",
                            reason="density_below_theta_low",
                            density_p_m2=density,
                            inference_ms=inference_ms,
                            timestamp_ns=int(timestamp_ns),
                        )
                    )
                    self._current_regime = "SPARSE"
                    self._up_streak = 0
                    self._down_streak = 0
            else:
                self._down_streak = 0

        return self._current_regime


__all__ = [
    "RegimeAdaptiveController",
    "RegimeTransition",
    "RegimeType",
]
