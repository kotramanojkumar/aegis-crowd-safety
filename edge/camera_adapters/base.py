"""Base contracts and protocols for Aegis Crowd Safety camera adapters.

All frames are strictly RAM-only (`bytes | bytearray`). No frame persistence or
disk-path abstractions are permitted at the adapter layer.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal, Protocol, runtime_checkable

SourceType = Literal["USB", "PHONE", "RTSP", "SIMULATED"]
VALID_SOURCE_TYPES: Final[tuple[SourceType, ...]] = (
    "USB",
    "PHONE",
    "RTSP",
    "SIMULATED",
)


class PhoneTransportSpec:
    """Transport constraints for paired phone-camera edge streams."""

    MAX_WIDTH_PX: Final[int] = 640
    TARGET_FPS: Final[float] = 2.0
    PAIRING_TTL_SECONDS: Final[int] = 300
    ONE_USE_TOKEN: Final[bool] = True
    REQUIRE_HTTPS_LAN: Final[bool] = True


@dataclass(frozen=True, slots=True)
class FramePacket:
    """In-memory video frame packet emitted by a camera adapter."""

    camera_id: str
    source_type: SourceType
    is_simulated: bool
    timestamp_ns: int
    width: int
    height: int
    frame_data: bytes | bytearray
    lat: float | None = None
    lon: float | None = None
    gps_consent: bool = False

    def __post_init__(self) -> None:
        if not self.camera_id:
            raise ValueError("camera_id must be a non-empty string")
        if self.source_type not in VALID_SOURCE_TYPES:
            raise ValueError(f"Unsupported source_type: {self.source_type!r}")
        if self.source_type == "SIMULATED" and not self.is_simulated:
            raise ValueError("SIMULATED source_type must set is_simulated=True")
        if self.width <= 0 or self.height <= 0:
            raise ValueError("width and height must be positive integers")
        if not isinstance(self.frame_data, (bytes, bytearray)):
            raise TypeError("frame_data must be in-memory bytes or bytearray")
        if not self.gps_consent and (self.lat is not None or self.lon is not None):
            raise ValueError(
                "lat and lon must be None when gps_consent is False"
            )


@dataclass(frozen=True, slots=True)
class AdapterHealth:
    """Runtime health snapshot reported by a camera adapter."""

    status: str
    fps: float
    latency_ms: float
    last_error: str | None
    is_simulated: bool


@runtime_checkable
class CameraAdapter(Protocol):
    """Protocol implemented by all live and simulated camera adapters."""

    def open(self) -> None:
        """Open the camera stream and allocate in-memory buffers."""
        ...

    def read_frame(self) -> FramePacket | None:
        """Read the next RAM-only frame packet, or None if unavailable."""
        ...

    def health(self) -> AdapterHealth:
        """Return the current adapter health snapshot."""
        ...

    def close(self) -> None:
        """Release camera resources and close the stream."""
        ...
