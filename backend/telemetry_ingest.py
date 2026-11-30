"""Privacy-preserving crowd count telemetry ingestion for Phase 2."""

from __future__ import annotations

import threading
from datetime import datetime

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

from backend.auth import get_current_user, require_roles
from backend.contracts import Role, TelemetryCountEvent, UserClaims


class TelemetryBuffer:
    """Thread-safe in-memory Phase 2 buffer storing latest per-zone count summaries."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._latest_by_zone: dict[str, TelemetryCountEvent] = {}

    def upsert(self, event: TelemetryCountEvent) -> TelemetryCountEvent:
        """Store or update the latest telemetry summary for a zone."""
        with self._lock:
            self._latest_by_zone[event.zone_id] = event
        return event

    def latest(self) -> dict[str, TelemetryCountEvent]:
        """Return a shallow copy of the latest per-zone telemetry summaries."""
        with self._lock:
            return dict(self._latest_by_zone)

    def clear(self) -> None:
        """Clear all buffered telemetry summaries (for testing)."""
        with self._lock:
            self._latest_by_zone.clear()


_DEFAULT_BUFFER = TelemetryBuffer()


def get_telemetry_buffer() -> TelemetryBuffer:
    """Return the process-wide Phase 2 TelemetryBuffer."""
    return _DEFAULT_BUFFER


class TelemetryIngestAck(BaseModel):
    """202 Accepted acknowledgment for ingested crowd count telemetry."""

    status: str = "accepted"
    zone_id: str
    is_simulated: bool
    ts: datetime


class TelemetryLatestResponse(BaseModel):
    """Latest per-zone crowd count telemetry summaries."""

    zones: dict[str, TelemetryCountEvent]
    count: int


router = APIRouter(tags=["telemetry"])


@router.post(
    "/api/v1/telemetry/counts",
    status_code=status.HTTP_202_ACCEPTED,
    response_model=TelemetryIngestAck,
)
def ingest_telemetry_counts(
    event: TelemetryCountEvent,
    current_user: UserClaims = Depends(
        require_roles(Role.admin, Role.supervisor, Role.security)
    ),
    buffer: TelemetryBuffer = Depends(get_telemetry_buffer),
) -> TelemetryIngestAck:
    """Ingest a privacy-preserving count telemetry event into the Phase 2 buffer."""
    _ = current_user
    stored = buffer.upsert(event)
    return TelemetryIngestAck(
        zone_id=stored.zone_id,
        is_simulated=stored.is_simulated,
        ts=stored.ts,
    )


@router.get(
    "/api/v1/telemetry/latest",
    response_model=TelemetryLatestResponse,
)
def get_latest_telemetry(
    current_user: UserClaims = Depends(get_current_user),
    buffer: TelemetryBuffer = Depends(get_telemetry_buffer),
) -> TelemetryLatestResponse:
    """Return latest in-memory per-zone count summaries for authenticated users."""
    _ = current_user
    zones = buffer.latest()
    return TelemetryLatestResponse(zones=zones, count=len(zones))
