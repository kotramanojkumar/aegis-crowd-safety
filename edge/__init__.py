"""Edge perception and camera integration package for Aegis Crowd Safety."""

from edge.camera_adapters import (
    AdapterHealth,
    CameraAdapter,
    FramePacket,
    PhoneTransportSpec,
    SimulatedCameraAdapter,
    SourceType,
)

__all__ = [
    "AdapterHealth",
    "CameraAdapter",
    "FramePacket",
    "PhoneTransportSpec",
    "SimulatedCameraAdapter",
    "SourceType",
]
