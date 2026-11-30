"""RTSP/IP camera adapter using OpenCV FFmpeg TCP transport and credential redaction."""

from __future__ import annotations

import logging
import os
import re
import time
from collections.abc import Callable
from typing import Any

import cv2

from edge.camera_adapters.base import (
    AdapterHealth,
    FramePacket,
    SourceType,
)
from edge.camera_adapters.usb import _encode_bgr_frame_ram

_LOGGER = logging.getLogger(__name__)
_RTSP_CREDENTIAL_PATTERN = re.compile(
    r"(rtsps?://)([^/\s]+)@",
    flags=re.IGNORECASE,
)


def redact_rtsp_url(url: str) -> str:
    """Mask userinfo credentials in an RTSP/RTSPS URL with `***:***@`."""
    return _RTSP_CREDENTIAL_PATTERN.sub(r"\1***:***@", url)


def _sanitize_error_message(message: str, raw_url: str) -> str:
    """Remove any raw RTSP URL or embedded credentials from error text."""
    sanitized = message
    if raw_url:
        sanitized = sanitized.replace(raw_url, redact_rtsp_url(raw_url))
    return redact_rtsp_url(sanitized)


def build_mediamtx_relay_url(
    stream_path: str,
    host: str = "127.0.0.1",
    port: int = 8554,
    scheme: str = "rtsp",
    username: str | None = None,
    password: str | None = None,
) -> str:
    """Construct a MediaMTX RTSP relay URL for a given stream path."""
    normalized_scheme = scheme.strip().lower()
    if normalized_scheme not in ("rtsp", "rtsps"):
        raise ValueError(f"Unsupported RTSP scheme: {scheme!r}")
    normalized_host = host.strip()
    if not normalized_host:
        raise ValueError("host must be a non-empty string")
    if port < 1 or port > 65535:
        raise ValueError("port must be between 1 and 65535")
    clean_path = stream_path.strip().lstrip("/")
    if not clean_path:
        raise ValueError("stream_path must be a non-empty string")

    auth = ""
    if username is not None and password is not None:
        auth = f"{username}:{password}@"
    elif username is not None:
        auth = f"{username}@"

    return f"{normalized_scheme}://{auth}{normalized_host}:{port}/{clean_path}"


def _ensure_tcp_ffmpeg_option() -> None:
    """Ensure OPENCV_FFMPEG_CAPTURE_OPTIONS includes `rtsp_transport;tcp`."""
    existing = os.environ.get("OPENCV_FFMPEG_CAPTURE_OPTIONS", "").strip()
    if not existing:
        os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "rtsp_transport;tcp"
        return

    parts = [part for part in existing.split("|") if part]
    updated: list[str] = []
    replaced = False
    for part in parts:
        if part.startswith("rtsp_transport;"):
            updated.append("rtsp_transport;tcp")
            replaced = True
        else:
            updated.append(part)
    if not replaced:
        updated.append("rtsp_transport;tcp")
    os.environ["OPENCV_FFMPEG_CAPTURE_OPTIONS"] = "|".join(updated)


class RTSPCameraAdapter:
    """Live RTSP/IP camera adapter backed by OpenCV CAP_FFMPEG over TCP."""

    source_type: SourceType = "RTSP"
    is_simulated: bool = False

    def __init__(
        self,
        url: str,
        camera_id: str = "rtsp-cam-01",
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
        if not url or not url.strip().lower().startswith(("rtsp://", "rtsps://")):
            raise ValueError(
                f"Invalid RTSP URL: {redact_rtsp_url(url or '')!r}"
            )
        if reconnect_backoff_s < 0 or max_reconnect_backoff_s < reconnect_backoff_s:
            raise ValueError("Invalid reconnect backoff configuration")
        if not gps_consent and (lat is not None or lon is not None):
            raise ValueError("lat and lon must be None when gps_consent is False")

        self._url = url.strip()
        self._redacted_url = redact_rtsp_url(self._url)
        self._camera_id = camera_id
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

    @property
    def redacted_url(self) -> str:
        """Return the credential-redacted RTSP URL."""
        return self._redacted_url

    def __repr__(self) -> str:
        return (
            f"RTSPCameraAdapter(camera_id={self._camera_id!r}, "
            f"url={self._redacted_url!r}, status={self._status!r})"
        )

    def _open_capture(self) -> None:
        _ensure_tcp_ffmpeg_option()
        capture = cv2.VideoCapture(self._url, cv2.CAP_FFMPEG)
        if capture is None or not capture.isOpened():
            if capture is not None:
                capture.release()
            raise RuntimeError(
                f"Unable to open RTSP stream {self._redacted_url}"
            )
        capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        self._capture = capture

    def _release_capture(self) -> None:
        if self._capture is not None:
            try:
                self._capture.release()
            finally:
                self._capture = None

    def open(self) -> None:
        """Open the RTSP stream over TCP FFmpeg with minimal buffering."""
        self._release_capture()
        try:
            self._open_capture()
        except Exception as exc:
            self._is_open = False
            self._status = "ERROR"
            self._last_error = _sanitize_error_message(str(exc), self._url)
            _LOGGER.warning(
                "RTSP open failed for %s: %s", self._camera_id, self._last_error
            )
            raise RuntimeError(self._last_error) from None

        self._is_open = True
        self._status = "OK"
        self._last_error = None
        self._current_backoff_s = self._base_backoff_s
        self._last_frame_ns = None

    def _attempt_reconnect(self, reason: str) -> bool:
        self._status = "RECONNECTING"
        self._last_error = _sanitize_error_message(reason, self._url)
        _LOGGER.warning(
            "RTSP reconnecting %s (%s): %s",
            self._camera_id,
            self._redacted_url,
            self._last_error,
        )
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
            self._last_error = _sanitize_error_message(str(exc), self._url)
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
        """Read the next RAM-only frame packet, reconnecting on stream failure."""
        if not self._is_open:
            return None

        try:
            packet = self._read_single_frame()
        except Exception as exc:
            packet = None
            reason = _sanitize_error_message(
                f"RTSP read error on {self._redacted_url}: {exc}",
                self._url,
            )
        else:
            reason = f"Failed to read frame from RTSP stream {self._redacted_url}"

        if packet is not None:
            return packet

        if not self._attempt_reconnect(reason):
            return None

        try:
            packet = self._read_single_frame()
        except Exception as exc:
            self._status = "ERROR"
            self._last_error = _sanitize_error_message(
                f"RTSP read error after reconnect on {self._redacted_url}: {exc}",
                self._url,
            )
            return None

        if packet is None:
            self._status = "ERROR"
            self._last_error = (
                f"RTSP stream {self._redacted_url} returned no frame after reconnect"
            )
        return packet

    def health(self) -> AdapterHealth:
        """Return current runtime health snapshot with redacted error strings."""
        return AdapterHealth(
            status=self._status,
            fps=self._fps if self._is_open and self._status == "OK" else 0.0,
            latency_ms=self._latency_ms if self._is_open and self._status == "OK" else 0.0,
            last_error=self._last_error,
            is_simulated=self.is_simulated,
        )

    def close(self) -> None:
        """Release RTSP capture resources and mark stream closed."""
        self._release_capture()
        self._is_open = False
        self._status = "CLOSED"
        self._fps = 0.0
        self._latency_ms = 0.0
