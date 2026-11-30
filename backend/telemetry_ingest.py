"""Privacy-preserving crowd count telemetry ingestion, capacity alerts, and WS broadcast."""

from __future__ import annotations

import threading
from datetime import datetime

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel

from backend.auth import get_current_user, require_roles
from backend.contracts import Role, TelemetryCountEvent, UserClaims
from backend.database import InMemoryAegisRepository, get_repository
from backend.ws import DashboardWebSocketManager, get_ws_manager


class TelemetryBuffer:
    """Thread-safe in-memory buffer storing latest per-zone count summaries."""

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
    """Return the process-wide TelemetryBuffer."""
    return _DEFAULT_BUFFER


class TelemetryIngestAck(BaseModel):
    """202 Accepted acknowledgment for ingested crowd count telemetry."""

    status: str = "accepted"
    zone_id: str
    is_simulated: bool
    ts: datetime
    alert_level: str | None = None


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
async def ingest_telemetry_counts(
    event: TelemetryCountEvent,
    current_user: UserClaims = Depends(
        require_roles(Role.admin, Role.supervisor, Role.security)
    ),
    buffer: TelemetryBuffer = Depends(get_telemetry_buffer),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
) -> TelemetryIngestAck:
    """Ingest count telemetry, evaluate capacity alerts, and broadcast over WebSocket."""
    stored = buffer.upsert(event)
    updated_zone, capacity_alert = repo.record_telemetry(stored)

    await ws_manager.emit(
        "zone.count_updated",
        {
            "zone_id": updated_zone.id if updated_zone is not None else stored.zone_id,
            "camera_id": stored.camera_id,
            "person_count": stored.person_count,
            "uncertainty_low": stored.uncertainty_low,
            "uncertainty_high": stored.uncertainty_high,
            "density_p_m2": stored.density_p_m2,
            "alert_level": updated_zone.alert_level if updated_zone is not None else "normal",
            "is_simulated": stored.is_simulated,
        },
        ts=stored.ts,
    )

    if capacity_alert is not None:
        await ws_manager.emit(
            "capacity.alert",
            capacity_alert.model_dump(mode="json"),
            ts=stored.ts,
        )
        repo.append_audit_log(
            actor_id=current_user.sub,
            actor_role=current_user.role.value,
            action="capacity.alert",
            resource_type="zone",
            resource_id=capacity_alert.zone_id,
            details={
                "previous_level": capacity_alert.previous_level,
                "alert_level": capacity_alert.alert_level,
                "person_count": capacity_alert.person_count,
                "capacity": capacity_alert.capacity,
                "utilization_pct": capacity_alert.utilization_pct,
            },
        )

    return TelemetryIngestAck(
        zone_id=stored.zone_id,
        is_simulated=stored.is_simulated,
        ts=stored.ts,
        alert_level=updated_zone.alert_level if updated_zone is not None else None,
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
