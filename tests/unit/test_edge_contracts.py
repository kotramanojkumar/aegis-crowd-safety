"""Unit tests for Phase 1 Edge & Camera Integration contracts."""

from __future__ import annotations

import pytest

from edge.camera_adapters.base import (
    AdapterHealth,
    CameraAdapter,
    FramePacket,
    PhoneTransportSpec,
)
from edge.camera_adapters.simulated import SimulatedCameraAdapter
from edge.density import DensityEstimate, DensityEstimator
from edge.detection import Detection, DetectionBatch, Detector
from edge.fusion import FusedObservation, SensorFusion
from edge.telemetry import TelemetryEvent, TelemetryPublisher
from edge.tracking import Track, Tracker, TrackingBatch


def test_phone_transport_spec_constants() -> None:
    """PhoneTransportSpec exposes the exact Phase 1 transport limits."""
    assert PhoneTransportSpec.MAX_WIDTH_PX == 640
    assert PhoneTransportSpec.TARGET_FPS == 2.0
    assert PhoneTransportSpec.PAIRING_TTL_SECONDS == 300
    assert PhoneTransportSpec.ONE_USE_TOKEN is True
    assert PhoneTransportSpec.REQUIRE_HTTPS_LAN is True


def test_frame_packet_gps_consent_enforcement() -> None:
    """lat and lon must be None whenever gps_consent is False."""
    with pytest.raises(ValueError, match="gps_consent"):
        FramePacket(
            camera_id="phone-01",
            source_type="PHONE",
            is_simulated=False,
            timestamp_ns=1_000,
            width=640,
            height=360,
            frame_data=b"\x00\x01",
            lat=12.9716,
            lon=None,
            gps_consent=False,
        )

    with pytest.raises(ValueError, match="gps_consent"):
        FramePacket(
            camera_id="phone-01",
            source_type="PHONE",
            is_simulated=False,
            timestamp_ns=1_000,
            width=640,
            height=360,
            frame_data=b"\x00\x01",
            lat=None,
            lon=77.5946,
            gps_consent=False,
        )

    no_gps = FramePacket(
        camera_id="phone-01",
        source_type="PHONE",
        is_simulated=False,
        timestamp_ns=1_000,
        width=640,
        height=360,
        frame_data=bytearray(b"\x00\x01"),
        gps_consent=False,
    )
    assert no_gps.lat is None
    assert no_gps.lon is None

    with_gps = FramePacket(
        camera_id="phone-01",
        source_type="PHONE",
        is_simulated=False,
        timestamp_ns=2_000,
        width=640,
        height=360,
        frame_data=b"\x02\x03",
        lat=12.9716,
        lon=77.5946,
        gps_consent=True,
    )
    assert with_gps.lat == 12.9716
    assert with_gps.lon == 77.5946


def test_frame_packet_ram_only_and_simulated_labelling() -> None:
    """FramePacket enforces in-memory bytes and explicit SIMULATED labelling."""
    with pytest.raises(TypeError, match="bytes or bytearray"):
        FramePacket(
            camera_id="usb-01",
            source_type="USB",
            is_simulated=False,
            timestamp_ns=1_000,
            width=640,
            height=480,
            frame_data="/tmp/frame.jpg",  # type: ignore[arg-type]
        )

    with pytest.raises(ValueError, match="is_simulated=True"):
        FramePacket(
            camera_id="sim-01",
            source_type="SIMULATED",
            is_simulated=False,
            timestamp_ns=1_000,
            width=640,
            height=480,
            frame_data=b"\x00",
        )

    packet = FramePacket(
        camera_id="sim-01",
        source_type="SIMULATED",
        is_simulated=True,
        timestamp_ns=1_000,
        width=640,
        height=480,
        frame_data=b"\x00",
    )
    assert not hasattr(packet, "save")
    assert not hasattr(packet, "file_path")


def test_simulated_camera_adapter_lifecycle() -> None:
    """SimulatedCameraAdapter satisfies CameraAdapter and deterministic RAM output."""
    adapter = SimulatedCameraAdapter(camera_id="sim-gate-a", width=640, height=360)
    assert isinstance(adapter, CameraAdapter)
    assert adapter.source_type == "SIMULATED"
    assert adapter.is_simulated is True

    # Before open(): no frames and CLOSED health
    assert adapter.read_frame() is None
    closed_health = adapter.health()
    assert isinstance(closed_health, AdapterHealth)
    assert closed_health.status == "CLOSED"
    assert closed_health.is_simulated is True

    # After open(): emits deterministic in-memory FramePackets
    adapter.open()
    open_health = adapter.health()
    assert open_health.status == "OK"
    assert open_health.fps == 2.0
    assert open_health.is_simulated is True

    frame1 = adapter.read_frame()
    frame2 = adapter.read_frame()
    assert frame1 is not None
    assert frame2 is not None
    assert frame1.camera_id == "sim-gate-a"
    assert frame1.source_type == "SIMULATED"
    assert frame1.is_simulated is True
    assert frame1.width == 640
    assert frame1.height == 360
    assert isinstance(frame1.frame_data, bytes)
    assert frame1.gps_consent is False
    assert frame1.lat is None
    assert frame1.lon is None
    assert frame1.frame_data != frame2.frame_data

    # Re-opening resets deterministic sequence
    adapter.close()
    assert adapter.read_frame() is None
    assert adapter.health().status == "CLOSED"

    adapter.open()
    frame1_replay = adapter.read_frame()
    assert frame1_replay is not None
    assert frame1_replay.frame_data == frame1.frame_data


def test_typed_interface_stubs_importable() -> None:
    """Phase 1 pipeline stubs expose expected dataclasses and Protocols."""
    det = Detection(x1=10.0, y1=20.0, x2=50.0, y2=80.0, confidence=0.95)
    det_batch = DetectionBatch(
        camera_id="sim-01",
        timestamp_ns=100,
        is_simulated=True,
        detections=(det,),
    )
    track = Track(track_id=1, detection=det)
    track_batch = TrackingBatch(
        camera_id="sim-01",
        timestamp_ns=100,
        is_simulated=True,
        tracks=(track,),
    )
    density = DensityEstimate(
        camera_id="sim-01",
        timestamp_ns=100,
        is_simulated=True,
        head_count=1,
        density_per_sqm=0.25,
    )
    fused = FusedObservation(
        zone_id="zone-a",
        timestamp_ns=100,
        is_simulated=True,
        total_count=1,
        max_density_per_sqm=0.25,
        contributing_cameras=("sim-01",),
    )
    event = TelemetryEvent(
        camera_id="sim-01",
        source_type="SIMULATED",
        is_simulated=True,
        timestamp_ns=100,
        health=AdapterHealth(
            status="OK",
            fps=2.0,
            latency_ms=0.5,
            last_error=None,
            is_simulated=True,
        ),
        observation=fused,
    )

    assert event.observation == fused
    assert density.head_count == len(track_batch.tracks) == len(det_batch.detections)
    assert Detector is not None
    assert Tracker is not None
    assert DensityEstimator is not None
    assert SensorFusion is not None
    assert TelemetryPublisher is not None
