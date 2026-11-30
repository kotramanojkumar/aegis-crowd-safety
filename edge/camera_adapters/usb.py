"""USB camera adapter using OpenCV with RAM-only frame packets and reconnect backoff."""

from __future__ import annotations

import sys
import time
from collections.abc import Callable
from typing import Any

import cv2
import numpy as np

from edge.camera_adapters.base import (
    AdapterHealth,
    FramePacket,
    SourceType,
)


def _encode_bgr_frame_ram(
    frame: np.ndarray,
    *,
    encode_jpeg: bool,
    jpeg_quality: int,
) -> tuple[int, int, bytes]:
    """Encode or serialize an in-memory BGR ndarray without touching disk."""
    height, width = int(frame.shape[0]), int(frame.shape[1])
    if width <= 0 or height <= 0:
        raise ValueError("Decoded frame must have positive dimensions")

    if not encode_jpeg:
        return width, height, frame.tobytes()

    ok, encoded = cv2.imencode(
        ".jpg",
        frame,
        [int(cv2.IMWRITE_JPEG_QUALITY), int(jpeg_quality)],
    )
    if not ok or encoded is None:
        raise RuntimeError("Failed to JPEG-encode frame in memory")
    return width, height, encoded.tobytes()


class USBCameraAdapter:
    """Live USB webcam adapter backed by OpenCV VideoCapture."""

    source_type: SourceType = "USB"
    is_simulated: bool = False

    def __init__(
        self,
        camera_id: str = "usb-cam-01",
        device_index: int = 0,
        reconnect_backoff_s: float = 0.5,
        max_reconnect_backoff_s: float = 8.0,
        encode_jpeg: bool = True,
        jpeg_quality: int = 85,
        lat: float | None = None,
        lon: float | None = None,
        gps_consent: bool = False,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        if not camera_id:
            raise ValueError("camera_id must be a non-empty string")
        if device_index < 0:
            raise ValueError("device_index must be >= 0")
        if reconnect_backoff_s < 0 or max_reconnect_backoff_s < reconnect_backoff_s:
            raise ValueError("Invalid reconnect backoff configuration")
        if not gps_consent and (lat is not None or lon is not None):
            raise ValueError("lat and lon must be None when gps_consent is False")

        self._camera_id = camera_id
        self._device_index = device_index
        self._base_backoff_s = reconnect_backoff_s
        self._current_backoff_s = reconnect_backoff_s
        self._max_backoff_s = max_reconnect_backoff_s
        self._encode_jpeg = encode_jpeg
        self._jpeg_quality = jpeg_quality
        self._lat = lat if gps_consent else None
        self._lon = lon if gps_consent else None
        self._gps_consent = gps_consent
        self._sleep_fn = sleep_fn

        self._capture: Any = None
        self._is_open = False
        self._status = "CLOSED"
        self._last_error: str | None = None
        self._fps = 0.0
        self._latency_ms = 0.0
        self._last_frame_ns: int | None = None

    @staticmethod
    def _select_backend() -> int:
        if sys.platform.startswith("win"):
            return int(cv2.CAP_DSHOW)
        return int(cv2.CAP_ANY)

    def _open_capture(self) -> None:
        backend = self._select_backend()
        capture = cv2.VideoCapture(self._device_index, backend)
        if capture is None or not capture.isOpened():
            if capture is not None:
                capture.release()
            raise RuntimeError(
                f"Unable to open USB camera device {self._device_index}"
            )
        self._capture = capture

    def _release_capture(self) -> None:
        if self._capture is not None:
            try:
                self._capture.release()
            finally:
                self._capture = None

    def open(self) -> None:
        """Open the USB camera stream and initialize in-memory capture state."""
        self._release_capture()
        try:
            self._open_capture()
        except Exception as exc:
            self._is_open = False
            self._status = "ERROR"
            self._last_error = str(exc)
            raise

        self._is_open = True
        self._status = "OK"
        self._last_error = None
        self._current_backoff_s = self._base_backoff_s
        self._last_frame_ns = None

    def _attempt_reconnect(self, reason: str) -> bool:
        self._status = "RECONNECTING"
        self._last_error = reason
        self._release_capture()

        if self._current_backoff_s > 0:
            self._sleep_fn(self._current_backoff_s)
        self._current_backoff_s = min(
            max(self._current_backoff_s * 2.0, self._base_backoff_s),
            self._max_backoff_s,
        )

        try:
            self._open_capture()
        except Exception as exc:
            self._status = "ERROR"
            self._last_error = str(exc)
            return False

        self._status = "OK"
        self._last_error = None
        return True

    def _read_single_frame(self) -> FramePacket | None:
        if self._capture is None or not self._capture.isOpened():
            return None

        start_ns = time.monotonic_ns()
        ok, frame = self._capture.read()
        if not ok or frame is None:
            return None

        width, height, payload = _encode_bgr_frame_ram(
            frame,
            encode_jpeg=self._encode_jpeg,
            jpeg_quality=self._jpeg_quality,
        )
        now_ns = time.monotonic_ns()
        self._latency_ms = max(0.0, (now_ns - start_ns) / 1_000_000.0)
        if self._last_frame_ns is not None and now_ns > self._last_frame_ns:
            dt_s = (now_ns - self._last_frame_ns) / 1_000_000_000.0
            instant_fps = 1.0 / dt_s
            self._fps = (
                instant_fps if self._fps == 0.0 else (0.7 * self._fps + 0.3 * instant_fps)
            )
        self._last_frame_ns = now_ns
        self._current_backoff_s = self._base_backoff_s
        self._status = "OK"
        self._last_error = None

        return FramePacket(
            camera_id=self._camera_id,
            source_type=self.source_type,
            is_simulated=self.is_simulated,
            timestamp_ns=now_ns,
            width=width,
            height=height,
            frame_data=payload,
            lat=self._lat,
            lon=self._lon,
            gps_consent=self._gps_consent,
        )

    def read_frame(self) -> FramePacket | None:
        """Read the next RAM-only frame packet, reconnecting with backoff on failure."""
        if not self._is_open:
            return None

        try:
            packet = self._read_single_frame()
        except Exception as exc:
            packet = None
            reason = f"USB read error on {self._camera_id}: {exc}"
        else:
            reason = f"Failed to read frame from USB camera {self._camera_id}"

        if packet is not None:
            return packet

        if not self._attempt_reconnect(reason):
            return None

        try:
            packet = self._read_single_frame()
        except Exception as exc:
            self._status = "ERROR"
            self._last_error = f"USB read error after reconnect on {self._camera_id}: {exc}"
            return None

        if packet is None:
            self._status = "ERROR"
            self._last_error = f"USB camera {self._camera_id} returned no frame after reconnect"
        return packet

    def health(self) -> AdapterHealth:
        """Return current runtime health snapshot."""
        return AdapterHealth(
            status=self._status,
            fps=self._fps if self._is_open and self._status == "OK" else 0.0,
            latency_ms=self._latency_ms if self._is_open and self._status == "OK" else 0.0,
            last_error=self._last_error,
            is_simulated=self.is_simulated,
        )

    def close(self) -> None:
        """Release OpenCV capture resources and mark stream closed."""
        self._release_capture()
        self._is_open = False
        self._status = "CLOSED"
        self._fps = 0.0
        self._latency_ms = 0.0
