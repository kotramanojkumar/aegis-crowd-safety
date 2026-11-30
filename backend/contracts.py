"""Typed Pydantic v2 domain and API contracts for Aegis Crowd Safety."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from backend.config import get_settings


class Role(str, Enum):
    """RBAC roles for Aegis responders and operators."""

    admin = "admin"
    supervisor = "supervisor"
    security = "security"
    medical = "medical"
    volunteer = "volunteer"


class SourceType(str, Enum):
    """Supported camera ingest source types."""

    USB = "USB"
    PHONE = "PHONE"
    RTSP = "RTSP"
    SIMULATED = "SIMULATED"


class IncidentStatus(str, Enum):
    """Finite state machine statuses for crowd safety incidents."""

    Created = "Created"
    Notified = "Notified"
    Acknowledged = "Acknowledged"
    Assigned = "Assigned"
    Resolved = "Resolved"


class ZoneType(str, Enum):
    """Spatial zone classifications."""

    general = "general"
    entry = "entry"
    exit = "exit"
    restricted = "restricted"
    danger = "danger"
    water_edge = "water_edge"
    medical = "medical"


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("Datetime must be timezone-aware (UTC).")
    return dt.astimezone(timezone.utc)


class TelemetryCountEvent(BaseModel):
    """Privacy-preserving crowd count telemetry (zero video/frame/image fields)."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str = Field(min_length=1)
    camera_id: str = Field(min_length=1)
    ts: datetime
    person_count: int = Field(ge=0)
    uncertainty_low: float = Field(ge=0.0)
    uncertainty_high: float = Field(ge=0.0)
    density_p_m2: float = Field(ge=0.0)
    correction_source: str | None = None
    is_simulated: bool

    @field_validator("ts")
    @classmethod
    def _validate_ts_utc(cls, value: datetime) -> datetime:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _validate_uncertainty_bounds(self) -> TelemetryCountEvent:
        if self.uncertainty_low > self.uncertainty_high:
            raise ValueError("uncertainty_low must be <= uncertainty_high.")
        return self


class ResponderLocationUpdate(BaseModel):
    """Consent-gated responder GPS location update."""

    model_config = ConfigDict(extra="forbid")

    responder_id: str = Field(min_length=1)
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    gps_consent: bool
    location_updated_at: datetime

    @field_validator("location_updated_at")
    @classmethod
    def _validate_location_updated_at_utc(cls, value: datetime) -> datetime:
        return _ensure_utc(value)

    @model_validator(mode="after")
    def _enforce_gps_consent(self) -> ResponderLocationUpdate:
        if not self.gps_consent:
            # Privacy-by-design: clear coordinates when consent is withdrawn/false.
            self.lat = None
            self.lon = None
        elif self.lat is None or self.lon is None:
            raise ValueError(
                "lat and lon are required when gps_consent is True."
            )
        return self

    def is_stale(
        self,
        now: datetime | None = None,
        threshold_sec: int | None = None,
    ) -> bool:
        """Return True if location_updated_at is older than threshold_sec."""
        ref_now = _ensure_utc(now) if now is not None else datetime.now(timezone.utc)
        threshold = (
            threshold_sec
            if threshold_sec is not None
            else get_settings().gps_stale_threshold_seconds
        )
        age_seconds = (ref_now - self.location_updated_at).total_seconds()
        return age_seconds > threshold


class LoginRequest(BaseModel):
    """Username/password login payload."""

    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=1)
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    """Bearer JWT response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserClaims(BaseModel):
    """Decoded JWT claims for an authenticated user."""

    sub: str
    username: str
    role: Role
    iat: int
    exp: int
