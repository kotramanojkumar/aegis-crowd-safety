"""Phone camera pairing manager and RAM-only HTTPS ingest adapter."""

from __future__ import annotations

import hashlib
import ipaddress
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

import cv2
import numpy as np

from edge.camera_adapters.base import (
    AdapterHealth,
    FramePacket,
    PhoneTransportSpec,
    SourceType,
)

_DISALLOWED_HOSTNAMES = frozenset({"localhost", "localhost.localdomain", "0.0.0.0", "::"})


@dataclass(frozen=True, slots=True)
class PairingTicket:
    """One-time LAN HTTPS pairing ticket returned to the operator UI."""

    camera_id: str
    token: str
    pairing_url: str
    expires_at: float
    ttl_seconds: int


@dataclass(slots=True)
class _StoredTokenRecord:
    camera_id: str
    expires_at: float
    used: bool = False


def _validate_lan_host(lan_ip: str) -> str:
    """Validate that the host is a reachable LAN address, rejecting localhost/loopback."""
    host = lan_ip.strip()
    if not host:
        raise ValueError("lan_ip must be a non-empty LAN address")

    stripped = host.strip("[]").lower()
    if stripped in _DISALLOWED_HOSTNAMES or stripped.endswith(".localhost"):
        raise ValueError(
            f"Host {lan_ip!r} is not reachable by a phone; provide a LAN IP"
        )

    try:
        addr = ipaddress.ip_address(stripped)
    except ValueError:
        return host

    if addr.is_loopback or addr.is_unspecified:
        raise ValueError(
            f"Loopback or unspecified IP {lan_ip!r} cannot be used for phone pairing"
        )

    if isinstance(addr, ipaddress.IPv6Address):
        return f"[{addr.compressed}]"
    return str(addr)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


class PhonePairingManager:
    """Manages short-lived, one-use 256-bit SHA-256-hashed phone pairing tokens."""

    def __init__(
        self,
        ttl_seconds: int = PhoneTransportSpec.PAIRING_TTL_SECONDS,
        now_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("ttl_seconds must be positive")
        self._ttl_seconds = ttl_seconds
        self._now_fn = now_fn
        self._lock = threading.Lock()
        self._tokens: dict[str, _StoredTokenRecord] = {}

    @property
    def ttl_seconds(self) -> int:
        """Configured pairing token TTL in seconds."""
        return self._ttl_seconds

    @staticmethod
    def build_pairing_url(lan_ip: str, port: int, token: str) -> str:
        """Build an HTTPS LAN pairing URL, rejecting localhost/loopback hosts."""
        if not token:
            raise ValueError("token must be non-empty")
        if port < 1 or port > 65535:
            raise ValueError("port must be between 1 and 65535")
        safe_host = _validate_lan_host(lan_ip)
        return f"https://{safe_host}:{port}/pair?token={token}"

    def _purge_expired_locked(self, now: float) -> None:
        expired_hashes = [
            digest
            for digest, rec in self._tokens.items()
            if now >= rec.expires_at
        ]
        for digest in expired_hashes:
            del self._tokens[digest]

    def create_pairing(
        self,
        camera_id: str,
        lan_ip: str,
        port: int = 8443,
    ) -> PairingTicket:
        """Issue a 256-bit random token, store only its SHA-256 hash, and return the URL."""
        if not camera_id:
            raise ValueError("camera_id must be a non-empty string")

        # 32 random bytes == 256 bits of cryptographic entropy.
        token = secrets.token_urlsafe(32)
        pairing_url = self.build_pairing_url(lan_ip=lan_ip, port=port, token=token)
        token_hash = _hash_token(token)

        now = self._now_fn()
        expires_at = now + self._ttl_seconds
        with self._lock:
            self._purge_expired_locked(now)
            self._tokens[token_hash] = _StoredTokenRecord(
                camera_id=camera_id,
                expires_at=expires_at,
                used=False,
            )

        return PairingTicket(
            camera_id=camera_id,
            token=token,
            pairing_url=pairing_url,
            expires_at=expires_at,
            ttl_seconds=self._ttl_seconds,
        )

    def redeem_token(self, token: str) -> str:
        """Redeem a pairing token once; rejects unknown, expired, or replayed tokens."""
        if not token:
            raise ValueError("Pairing token is required")

        token_hash = _hash_token(token)
        now = self._now_fn()

        with self._lock:
            record = self._tokens.get(token_hash)
            if record is None:
                raise ValueError("Pairing token is invalid")
            if now >= record.expires_at:
                del self._tokens[token_hash]
                raise ValueError("Pairing token has expired")
            if record.used:
                raise ValueError("Pairing token has already been used")
            record.used = True
            return record.camera_id


class PhoneCameraAdapter:
    """Phone camera adapter that decodes, resizes, and rate-limits JPEG frames in RAM."""

    source_type: SourceType = "PHONE"
    is_simulated: bool = False

    def __init__(
        self,
        camera_id: str = "phone-cam-01",
        max_width_px: int = PhoneTransportSpec.MAX_WIDTH_PX,
        target_fps: float = PhoneTransportSpec.TARGET_FPS,
        jpeg_quality: int = 80,
        now_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if not camera_id:
            raise ValueError("camera_id must be a non-empty string")
        if max_width_px <= 0:
            raise ValueError("max_width_px must be positive")
        if target_fps <= 0:
            raise ValueError("target_fps must be positive")

        self._camera_id = camera_id
        self._max_width_px = max_width_px
        self._target_fps = target_fps
        self._min_interval_s = 1.0 / target_fps
        self._jpeg_quality = jpeg_quality
        self._now_fn = now_fn

        self._lock = threading.Lock()
        self._is_open = False
        self._status = "CLOSED"
        self._last_error: str | None = None
        self._last_accept_time: float | None = None
        self._fps = 0.0
        self._latency_ms = 0.0
        self._latest_packet: FramePacket | None = None

    def open(self) -> None:
        """Open the phone camera adapter for in-memory frame ingestion."""
        with self._lock:
            self._is_open = True
            self._status = "OK"
            self._last_error = None
            self._last_accept_time = None
            self._latest_packet = None

    def ingest_jpeg(
        self,
        jpeg_bytes: bytes | bytearray,
        lat: float | None = None,
        lon: float | None = None,
        gps_consent: bool = False,
    ) -> FramePacket | None:
        """Decode JPEG in RAM, resize to max 640px width, rate-limit to ~2 FPS.

        Optional GPS coordinates are attached solely as camera/site location
        when `gps_consent=True`, and explicitly cleared when `gps_consent=False`.
        """
        if not isinstance(jpeg_bytes, (bytes, bytearray)) or len(jpeg_bytes) == 0:
            raise ValueError("jpeg_bytes must be non-empty bytes or bytearray")

        start_ns = time.monotonic_ns()
        with self._lock:
            if not self._is_open:
                raise RuntimeError("PhoneCameraAdapter must be opened before ingesting frames")

            now = self._now_fn()
            if (
                self._last_accept_time is not None
                and (now - self._last_accept_time) < self._min_interval_s
            ):
                return None

        buf = np.frombuffer(jpeg_bytes, dtype=np.uint8)
        frame = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if frame is None or frame.size == 0:
            with self._lock:
                self._status = "ERROR"
                self._last_error = "Failed to decode incoming JPEG frame"
            raise ValueError("Invalid JPEG payload")

        height, width = int(frame.shape[0]), int(frame.shape[1])
        if width > self._max_width_px:
            new_width = self._max_width_px
            new_height = max(1, int(round(height * (self._max_width_px / width))))
            frame = cv2.resize(
                frame,
                (new_width, new_height),
                interpolation=cv2.INTER_AREA,
            )
            height, width = new_height, new_width

        ok, encoded = cv2.imencode(
            ".jpg",
            frame,
            [int(cv2.IMWRITE_JPEG_QUALITY), int(self._jpeg_quality)],
        )
        if not ok or encoded is None:
            with self._lock:
                self._status = "ERROR"
                self._last_error = "Failed to re-encode resized JPEG frame"
            raise RuntimeError("Failed to encode resized JPEG frame in memory")

        end_ns = time.monotonic_ns()
        latency_ms = max(0.0, (end_ns - start_ns) / 1_000_000.0)

        # Attach GPS only as camera/site location when explicit consent is granted.
        safe_lat = lat if gps_consent else None
        safe_lon = lon if gps_consent else None

        packet = FramePacket(
            camera_id=self._camera_id,
            source_type=self.source_type,
            is_simulated=self.is_simulated,
            timestamp_ns=end_ns,
            width=width,
            height=height,
            frame_data=encoded.tobytes(),
            lat=safe_lat,
            lon=safe_lon,
            gps_consent=bool(gps_consent),
        )

        with self._lock:
            if self._last_accept_time is not None and now > self._last_accept_time:
                instant_fps = 1.0 / (now - self._last_accept_time)
                self._fps = (
                    instant_fps
                    if self._fps == 0.0
                    else (0.7 * self._fps + 0.3 * instant_fps)
                )
            self._last_accept_time = now
            self._latency_ms = latency_ms
            self._status = "OK"
            self._last_error = None
            self._latest_packet = packet

        return packet

    def read_frame(self) -> FramePacket | None:
        """Consume and return the latest ingested RAM-only frame packet, if any."""
        with self._lock:
            if not self._is_open:
                return None
            packet = self._latest_packet
            self._latest_packet = None
            return packet

    def health(self) -> AdapterHealth:
        """Return current runtime health snapshot."""
        with self._lock:
            return AdapterHealth(
                status=self._status,
                fps=self._fps if self._is_open and self._status == "OK" else 0.0,
                latency_ms=self._latency_ms if self._is_open and self._status == "OK" else 0.0,
                last_error=self._last_error,
                is_simulated=self.is_simulated,
            )

    def close(self) -> None:
        """Close the phone camera adapter and discard any buffered RAM frame."""
        with self._lock:
            self._is_open = False
            self._status = "CLOSED"
            self._fps = 0.0
            self._latency_ms = 0.0
            self._latest_packet = None
