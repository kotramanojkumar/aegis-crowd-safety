"""Unit tests for Phase 2 Camera Integration adapters and stream manager."""

from __future__ import annotations

import hashlib
import os
from unittest.mock import MagicMock, patch

import cv2
import numpy as np
import pytest

from edge.camera_adapters.base import CameraAdapter, FramePacket, PhoneTransportSpec
from edge.camera_adapters.manager import BoundedFrameQueue, CameraStreamMonitor
from edge.camera_adapters.phone import PhoneCameraAdapter, PhonePairingManager
from edge.camera_adapters.rtsp import (
    RTSPCameraAdapter,
    build_mediamtx_relay_url,
    redact_rtsp_url,
)
from edge.camera_adapters.usb import USBCameraAdapter


def _make_bgr_frame(width: int = 320, height: int = 240) -> np.ndarray:
    """Create a synthetic in-memory BGR image array."""
    frame = np.zeros((height, width, 3), dtype=np.uint8)
    frame[:, :, 1] = 180
    return frame


def _make_jpeg_bytes(width: int = 1280, height: int = 720) -> bytes:
    """Encode a synthetic BGR image to JPEG bytes strictly in RAM."""
    ok, encoded = cv2.imencode(".jpg", _make_bgr_frame(width=width, height=height))
    assert ok and encoded is not None
    return encoded.tobytes()


# ---------------------------------------------------------------------------
# USBCameraAdapter
# ---------------------------------------------------------------------------


def test_usb_camera_adapter_open_read_and_close() -> None:
    """USBCameraAdapter opens with platform backend and emits RAM-only FramePackets."""
    fake_cap = MagicMock()
    fake_cap.isOpened.return_value = True
    fake_cap.read.return_value = (True, _make_bgr_frame(320, 240))

    with (
        patch("edge.camera_adapters.usb.sys.platform", "win32"),
        patch("edge.camera_adapters.usb.cv2.VideoCapture", return_value=fake_cap) as vc_mock,
    ):
        adapter = USBCameraAdapter(camera_id="usb-01", device_index=0)
        assert isinstance(adapter, CameraAdapter)
        adapter.open()
        vc_mock.assert_called_once_with(0, cv2.CAP_DSHOW)

        packet = adapter.read_frame()
        assert packet is not None
        assert packet.camera_id == "usb-01"
        assert packet.source_type == "USB"
        assert packet.is_simulated is False
        assert packet.width == 320
        assert packet.height == 240
        assert isinstance(packet.frame_data, bytes)
        assert len(packet.frame_data) > 0

        health = adapter.health()
        assert health.status == "OK"
        assert health.is_simulated is False
        assert health.last_error is None

        adapter.close()
        assert adapter.health().status == "CLOSED"
        fake_cap.release.assert_called()


def test_usb_camera_adapter_non_windows_backend() -> None:
    """USBCameraAdapter uses CAP_ANY on non-Windows platforms."""
    fake_cap = MagicMock()
    fake_cap.isOpened.return_value = True

    with (
        patch("edge.camera_adapters.usb.sys.platform", "linux"),
        patch("edge.camera_adapters.usb.cv2.VideoCapture", return_value=fake_cap) as vc_mock,
    ):
        adapter = USBCameraAdapter(camera_id="usb-linux", device_index=1)
        adapter.open()
        vc_mock.assert_called_once_with(1, cv2.CAP_ANY)
        adapter.close()


def test_usb_camera_adapter_reconnects_on_read_failure() -> None:
    """USBCameraAdapter backs off and reconnects when capture.read fails."""
    bad_cap = MagicMock()
    bad_cap.isOpened.return_value = True
    bad_cap.read.return_value = (False, None)

    good_cap = MagicMock()
    good_cap.isOpened.return_value = True
    good_cap.read.return_value = (True, _make_bgr_frame(160, 120))

    sleeps: list[float] = []
    with patch(
        "edge.camera_adapters.usb.cv2.VideoCapture",
        side_effect=[bad_cap, good_cap],
    ) as vc_mock:
        adapter = USBCameraAdapter(
            camera_id="usb-retry",
            reconnect_backoff_s=0.25,
            sleep_fn=sleeps.append,
        )
        adapter.open()
        packet = adapter.read_frame()

        assert packet is not None
        assert packet.width == 160
        assert packet.height == 120
        assert vc_mock.call_count == 2
        assert sleeps == [0.25]
        assert adapter.health().status == "OK"
        assert adapter.health().last_error is None
        adapter.close()


# ---------------------------------------------------------------------------
# RTSPCameraAdapter
# ---------------------------------------------------------------------------


def test_redact_rtsp_url_and_mediamtx_helper() -> None:
    """redact_rtsp_url masks credentials while preserving host and path."""
    assert (
        redact_rtsp_url("rtsp://admin:secret123@192.168.1.50:554/stream1")
        == "rtsp://***:***@192.168.1.50:554/stream1"
    )
    assert (
        redact_rtsp_url("rtsps://operator:p@ss@cam.local/live")
        == "rtsps://***:***@cam.local/live"
    )
    assert (
        redact_rtsp_url("rtsp://192.168.1.50:554/stream1")
        == "rtsp://192.168.1.50:554/stream1"
    )

    relay = build_mediamtx_relay_url(
        stream_path="/gate-north",
        host="10.0.0.5",
        port=8554,
        username="relay",
        password="pw",
    )
    assert relay == "rtsp://relay:pw@10.0.0.5:8554/gate-north"


def test_rtsp_camera_adapter_redacts_credentials_and_reconnects() -> None:
    """RTSPCameraAdapter never exposes credentials in errors/repr and uses TCP."""
    secret_url = "rtsp://user:secret@192.168.1.20:554/h264"

    failing_cap = MagicMock()
    failing_cap.isOpened.return_value = False

    bad_read_cap = MagicMock()
    bad_read_cap.isOpened.return_value = True
    bad_read_cap.read.return_value = (False, None)

    good_cap = MagicMock()
    good_cap.isOpened.return_value = True
    good_cap.read.return_value = (True, _make_bgr_frame(320, 180))

    # 1. Open failure redacts credentials in raised exception and health().last_error
    with patch("edge.camera_adapters.rtsp.cv2.VideoCapture", return_value=failing_cap):
        adapter = RTSPCameraAdapter(url=secret_url, camera_id="rtsp-01")
        assert "user:secret@" not in repr(adapter)
        assert "***:***@192.168.1.20:554/h264" in repr(adapter)

        with pytest.raises(RuntimeError) as exc_info:
            adapter.open()
        assert "user:secret@" not in str(exc_info.value)
        assert "secret" not in str(exc_info.value)
        assert "user:secret@" not in (adapter.health().last_error or "")
        assert "***:***@192.168.1.20:554/h264" in (adapter.health().last_error or "")

    # 2. Successful open sets TCP FFmpeg option and buffersize=1, and reconnects on failure
    sleeps: list[float] = []
    with (
        patch.dict(os.environ, {}, clear=False),
        patch(
            "edge.camera_adapters.rtsp.cv2.VideoCapture",
            side_effect=[bad_read_cap, good_cap],
        ) as vc_mock,
    ):
        os.environ.pop("OPENCV_FFMPEG_CAPTURE_OPTIONS", None)
        adapter = RTSPCameraAdapter(
            url=secret_url,
            camera_id="rtsp-02",
            reconnect_backoff_s=0.1,
            sleep_fn=sleeps.append,
        )
        adapter.open()
        assert "rtsp_transport;tcp" in os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"]
        vc_mock.assert_called_with(secret_url, cv2.CAP_FFMPEG)
        bad_read_cap.set.assert_called_with(cv2.CAP_PROP_BUFFERSIZE, 1)

        packet = adapter.read_frame()
        assert packet is not None
        assert packet.source_type == "RTSP"
        assert packet.is_simulated is False
        assert vc_mock.call_count == 2
        assert sleeps == [0.1]
        assert adapter.health().status == "OK"
        adapter.close()


# ---------------------------------------------------------------------------
# PhonePairingManager & PhoneCameraAdapter
# ---------------------------------------------------------------------------


def test_phone_pairing_manager_security_and_lifecycle() -> None:
    """PhonePairingManager enforces 256-bit SHA-256 tokens, 5-min TTL, one-use, and LAN IP."""
    clock = [1000.0]
    manager = PhonePairingManager(
        ttl_seconds=PhoneTransportSpec.PAIRING_TTL_SECONDS,
        now_fn=lambda: clock[0],
    )
    assert manager.ttl_seconds == 300

    # Localhost / loopback rejected
    for bad_host in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        with pytest.raises(ValueError):
            manager.create_pairing(camera_id="phone-01", lan_ip=bad_host, port=8443)

    # Valid LAN IP produces HTTPS pairing URL and stores only SHA-256 hash
    ticket = manager.create_pairing(camera_id="phone-01", lan_ip="192.168.1.42", port=8443)
    assert ticket.pairing_url == f"https://192.168.1.42:8443/pair?token={ticket.token}"
    expected_hash = hashlib.sha256(ticket.token.encode("utf-8")).hexdigest()
    assert expected_hash in manager._tokens
    assert ticket.token not in manager._tokens

    # One-use redemption succeeds once and rejects replay
    assert manager.redeem_token(ticket.token) == "phone-01"
    with pytest.raises(ValueError, match="already been used"):
        manager.redeem_token(ticket.token)

    # Expiry after 300 seconds
    ticket2 = manager.create_pairing(camera_id="phone-02", lan_ip="192.168.1.42", port=8443)
    clock[0] += 300.0
    with pytest.raises(ValueError, match="expired"):
        manager.redeem_token(ticket2.token)


def test_phone_camera_adapter_resize_rate_limit_and_gps_consent() -> None:
    """PhoneCameraAdapter resizes to <=640px in RAM, rate-limits ~2 FPS, and guards GPS."""
    clock = [10.0]
    adapter = PhoneCameraAdapter(
        camera_id="phone-01",
        now_fn=lambda: clock[0],
    )
    adapter.open()

    wide_jpeg = _make_jpeg_bytes(width=1280, height=720)

    # gps_consent=False must clear lat/lon even if coordinates were supplied
    packet = adapter.ingest_jpeg(
        wide_jpeg,
        lat=12.9716,
        lon=77.5946,
        gps_consent=False,
    )
    assert packet is not None
    assert packet.source_type == "PHONE"
    assert packet.is_simulated is False
    assert packet.width == 640
    assert packet.height == 360
    assert packet.lat is None
    assert packet.lon is None
    assert packet.gps_consent is False
    assert isinstance(packet.frame_data, bytes)

    # Immediate second frame within 0.5s is rate-limited
    clock[0] += 0.1
    assert adapter.ingest_jpeg(wide_jpeg, lat=12.9716, lon=77.5946, gps_consent=True) is None

    # After 0.5s (~2 FPS), frame is accepted and GPS attached when gps_consent=True
    clock[0] += 0.45
    small_jpeg = _make_jpeg_bytes(width=320, height=240)
    packet2 = adapter.ingest_jpeg(
        small_jpeg,
        lat=12.9716,
        lon=77.5946,
        gps_consent=True,
    )
    assert packet2 is not None
    assert packet2.width == 320
    assert packet2.height == 240
    assert packet2.lat == 12.9716
    assert packet2.lon == 77.5946
    assert packet2.gps_consent is True

    # read_frame returns the latest ingested packet
    assert adapter.read_frame() == packet2
    assert adapter.read_frame() is None
    adapter.close()


# ---------------------------------------------------------------------------
# BoundedFrameQueue & CameraStreamMonitor
# ---------------------------------------------------------------------------


def test_bounded_frame_queue_drop_oldest() -> None:
    """BoundedFrameQueue(maxlen=2) with 4 pushes keeps newest 2 and counts 2 drops."""
    queue = BoundedFrameQueue(maxlen=2)
    packets = [
        FramePacket(
            camera_id="cam-01",
            source_type="USB",
            is_simulated=False,
            timestamp_ns=idx,
            width=640,
            height=360,
            frame_data=f"frame-{idx}".encode("ascii"),
        )
        for idx in range(4)
    ]

    for pkt in packets:
        queue.push(pkt)

    assert len(queue) == 2
    assert queue.dropped_frames == 2
    assert queue.pop() == packets[2]
    assert queue.pop() == packets[3]
    assert queue.pop() is None


def test_camera_stream_monitor_polls_and_recovers() -> None:
    """CameraStreamMonitor polls multiple adapters and recovers from read errors."""
    flaky_adapter = MagicMock(spec=CameraAdapter)
    sample_packet = FramePacket(
        camera_id="cam-flaky",
        source_type="USB",
        is_simulated=False,
        timestamp_ns=1234,
        width=320,
        height=240,
        frame_data=b"abc",
    )
    flaky_adapter.read_frame.side_effect = [RuntimeError("boom"), sample_packet]

    monitor = CameraStreamMonitor(queue_maxlen=4)
    q = monitor.register("cam-flaky", flaky_adapter)
    monitor.open_all()

    first = monitor.poll_once()
    assert first["cam-flaky"] is None
    flaky_adapter.close.assert_called_once()
    assert flaky_adapter.open.call_count == 2

    second = monitor.poll_once()
    assert second["cam-flaky"] == sample_packet
    assert q.pop() == sample_packet

    monitor.close_all()
