"""Camera adapter interfaces and implementations."""

from edge.camera_adapters.base import (
    VALID_SOURCE_TYPES,
    AdapterHealth,
    CameraAdapter,
    FramePacket,
    PhoneTransportSpec,
    SourceType,
)
from edge.camera_adapters.simulated import SimulatedCameraAdapter

__all__ = [
    "AdapterHealth",
    "CameraAdapter",
    "FramePacket",
    "PhoneTransportSpec",
    "SimulatedCameraAdapter",
    "SourceType",
    "VALID_SOURCE_TYPES",
]
