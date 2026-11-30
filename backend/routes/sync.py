"""Edge-to-cloud idempotent synchronization endpoints and conflict-safe ingestion."""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import get_current_user, require_roles
from backend.config import get_settings
from backend.contracts import Role, TelemetryCountEvent, UserClaims
from backend.database import EntityNotFoundError, IncidentRecord, get_repository
from backend.incidents.dedup_and_escalation import IncidentDeduplicator
from backend.ws import DashboardWebSocketManager, get_ws_manager

router = APIRouter(tags=["sync"])


class SyncEventItem(BaseModel):
    """Single metadata-only event pushed from a local edge node."""

    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1)
    edge_id: str = Field(min_length=1)
    seq: int = Field(ge=1)
    event_type: str = Field(min_length=1)
    event_ts: datetime
    payload: dict[str, Any] = Field(default_factory=dict)


class SyncBatchRequest(BaseModel):
    """Batch of ordered edge sync events."""

    model_config = ConfigDict(extra="forbid")

    edge_id: str = Field(min_length=1)
    events: list[SyncEventItem] = Field(default_factory=list, max_length=200)


class SyncBatchResponse(BaseModel):
    """Server acknowledgement listing processed, duplicate, and stale-ignored event IDs."""

    status: str = "ok"
    edge_id: str
    acked_event_ids: list[str]
    duplicate_event_ids: list[str]
    stale_ignored_event_ids: list[str]
    last_seq: int


class _SyncStateStore:
    """Thread-safe idempotency and edge sequence tracker."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._processed: set[tuple[str, str]] = set()
        self._edge_state: dict[str, dict[str, Any]] = {}
        self._dedup = IncidentDeduplicator(max_distance_m=50.0, window_seconds=300.0)

    def clear(self) -> None:
        with self._lock:
            self._processed.clear()
            self._edge_state.clear()

    def is_processed(self, edge_id: str, event_id: str) -> bool:
        with self._lock:
            return (edge_id, event_id) in self._processed

    def mark_processed(self, edge_id: str, event_id: str, seq: int) -> None:
        with self._lock:
            self._processed.add((edge_id, event_id))
            entry = self._edge_state.setdefault(
                edge_id,
                {"edge_id": edge_id, "last_seq": 0, "last_sync_at": None, "acked_count": 0},
            )
            if seq > int(entry["last_seq"]):
                entry["last_seq"] = seq
            entry["last_sync_at"] = datetime.now(timezone.utc).isoformat()
            entry["acked_count"] = int(entry["acked_count"]) + 1

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "edges": [dict(v) for v in self._edge_state.values()],
                "total_acked_events": len(self._processed),
            }

    @property
    def dedup(self) -> IncidentDeduplicator:
        return self._dedup


_SYNC_STORE = _SyncStateStore()


def get_sync_store() -> _SyncStateStore:
    return _SYNC_STORE


def _utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


@router.post("/api/v1/sync/events", status_code=status.HTTP_202_ACCEPTED, response_model=SyncBatchResponse)
async def ingest_sync_batch(
    batch: SyncBatchRequest,
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor, Role.security)),
    repo: Any = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
    sync_store: _SyncStateStore = Depends(get_sync_store),
) -> SyncBatchResponse:
    """Idempotently ingest outbound edge events with duplicate and stale-write protection."""
    acked: list[str] = []
    dups: list[str] = []
    stale: list[str] = []

    for item in sorted(batch.events, key=lambda e: e.seq):
        if sync_store.is_processed(item.edge_id, item.event_id):
            acked.append(item.event_id)
            dups.append(item.event_id)
            continue

        ev_ts = _utc(item.event_ts)

        if item.event_type == "telemetry.count":
            telemetry = TelemetryCountEvent.model_validate(item.payload)
            try:
                zone = repo.get_zone(telemetry.zone_id)
                if _utc(zone.updated_at) > ev_ts:
                    # Do not overwrite newer zone count with older offline data
                    stale.append(item.event_id)
                    acked.append(item.event_id)
                    sync_store.mark_processed(item.edge_id, item.event_id, item.seq)
                    continue
            except EntityNotFoundError:
                pass
            updated_zone, _ = repo.record_telemetry(telemetry)
            await ws_manager.emit(
                "zone.count_updated",
                {
                    "zone_id": updated_zone.id if updated_zone is not None else telemetry.zone_id,
                    "camera_id": telemetry.camera_id,
                    "person_count": telemetry.person_count,
                    "uncertainty_low": telemetry.uncertainty_low,
                    "uncertainty_high": telemetry.uncertainty_high,
                    "density_p_m2": telemetry.density_p_m2,
                    "alert_level": updated_zone.alert_level if updated_zone is not None else "normal",
                    "is_simulated": telemetry.is_simulated,
                    "source_edge_id": item.edge_id,
                },
                ts=telemetry.ts,
            )

        elif item.event_type == "incident.upsert":
            p = item.payload
            zone_id = str(p.get("zone_id", ""))
            title = str(p.get("title", "Edge Incident"))
            severity = str(p.get("severity", "high"))
            inc_id = p.get("incident_id")
            lat = p.get("lat")
            lon = p.get("lon")
            is_sim = bool(p.get("is_simulated", False))

            # Check duplicate by incident_id or spatial/temporal deduplicator
            candidate = IncidentRecord(
                id=str(inc_id or item.event_id),
                zone_id=zone_id,
                severity=severity,
                title=title,
                description=p.get("description"),
                lat=lat,
                lon=lon,
                created_at=ev_ts,
                updated_at=ev_ts,
            )
            existing_incidents = repo.list_incidents()
            dup = sync_store.dedup.find_duplicate(candidate, existing_incidents)
            if dup is None:
                existing_by_id = None
                try:
                    existing_by_id = repo.get_incident(candidate.id)
                except EntityNotFoundError:
                    existing_by_id = None
                if existing_by_id is not None:
                    if _utc(existing_by_id.updated_at) > ev_ts:
                        stale.append(item.event_id)
                else:
                    created = repo.create_incident(
                        zone_id=zone_id,
                        severity=severity,
                        title=title,
                        description=p.get("description"),
                        lat=lat,
                        lon=lon,
                    )
                    await ws_manager.emit(
                        "incident.state_changed",
                        {
                            "incident_id": created.id,
                            "zone_id": created.zone_id,
                            "status": created.status.value,
                            "severity": created.severity,
                            "title": created.title,
                            "is_simulated": is_sim,
                            "source_edge_id": item.edge_id,
                        },
                        ts=ev_ts,
                    )

        sync_store.mark_processed(item.edge_id, item.event_id, item.seq)
        acked.append(item.event_id)

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="sync.batch_ingested",
        resource_type="sync",
        resource_id=batch.edge_id,
        details={"acked": len(acked), "duplicates": len(dups), "stale_ignored": len(stale)},
    )

    snap = sync_store.snapshot()
    edge_entry = next((e for e in snap["edges"] if e["edge_id"] == batch.edge_id), None)
    return SyncBatchResponse(
        edge_id=batch.edge_id,
        acked_event_ids=acked,
        duplicate_event_ids=dups,
        stale_ignored_event_ids=stale,
        last_seq=int(edge_entry["last_seq"]) if edge_entry else 0,
    )


@router.get("/api/v1/sync/status")
def get_sync_status(
    current_user: UserClaims = Depends(get_current_user),
    sync_store: _SyncStateStore = Depends(get_sync_store),
) -> dict[str, Any]:
    """Return active deployment mode and outbound edge sync status."""
    _ = current_user
    settings = get_settings()
    snap = sync_store.snapshot()
    return {
        "deployment_mode": settings.deployment_mode,
        "edges": snap["edges"],
        "total_acked_events": snap["total_acked_events"],
    }
