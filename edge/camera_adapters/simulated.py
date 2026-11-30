"""Deterministic simulated camera adapter for Phase 1 contract testing."""

from __future__ import annotations

import hashlib
import time

from edge.camera_adapters.base import (
    AdapterHealth,
    FramePacket,
    SourceType,
)


class SimulatedCameraAdapter:
    """In-memory synthetic camera adapter explicitly labelled as SIMULATED."""

    source_type: SourceType = "SIMULATED"
    is_simulated: bool = True

    def __init__(
        self,
        camera_id: str = "sim-cam-01",
        width: int = 640,
        height: int = 360,
        fps: float = 2.0,
        lat: float | None = None,
        lon: float | None = None,
        gps_consent: bool = False,
    ) -> None:
        if not gps_consent and (lat is not None or lon is not None):
            raise ValueError("lat and lon must be None when gps_consent is False")
        self._camera_id = camera_id
        self._width = width
        self._height = height
        self._fps = fps
        self._lat = lat
        self._lon = lon
        self._gps_consent = gps_consent
        self._is_open = False
        self._frame_index = 0

    def open(self) -> None:
        """Open the simulated stream."""
        self._is_open = True
        self._frame_index = 0

    def read_frame(self) -> FramePacket | None:
        """Generate a deterministic in-memory synthetic FramePacket."""
        if not self._is_open:
            return None

        self._frame_index += 1
        seed = f"{self._camera_id}:{self._width}x{self._height}:{self._frame_index}".encode(
            "utf-8"
        )
        digest = hashlib.sha256(seed).digest()
        # Deterministic compact synthetic payload in RAM only (no disk I/O).
        payload = digest * 4

        return FramePacket(
            camera_id=self._camera_id,
            source_type=self.source_type,
            is_simulated=self.is_simulated,
            timestamp_ns=time.monotonic_ns(),
            width=self._width,
            height=self._height,
            frame_data=payload,
            lat=self._lat if self._gps_consent else None,
            lon=self._lon if self._gps_consent else None,
            gps_consent=self._gps_consent,
        )

    def health(self) -> AdapterHealth:
        """Return health status for the simulated camera adapter."""
        return AdapterHealth(
            status="OK" if self._is_open else "CLOSED",
            fps=self._fps if self._is_open else 0.0,
            latency_ms=0.5 if self._is_open else 0.0,
            last_error=None,
            is_simulated=self.is_simulated,
        )

    def close(self) -> None:
        """Close the simulated stream."""
        self._is_open = False
