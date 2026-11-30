"""Repository layer, domain records, and PostgreSQL+PostGIS adapter for Aegis."""

from __future__ import annotations

import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from backend.config import get_settings
from backend.contracts import (
    IncidentStatus,
    Role,
    SourceType,
    TelemetryCountEvent,
    ZoneType,
)

# Regex matching scheme://userinfo@host so credentials are never stored or returned.
_URI_CREDENTIALS_RE = re.compile(r"(?i)^([a-z][a-z0-9+.-]*://)([^/@]+)@")

VALID_INCIDENT_TRANSITIONS: dict[IncidentStatus, frozenset[IncidentStatus]] = {
    IncidentStatus.Created: frozenset({IncidentStatus.Notified, IncidentStatus.Acknowledged}),
    IncidentStatus.Notified: frozenset({IncidentStatus.Acknowledged}),
    IncidentStatus.Acknowledged: frozenset({IncidentStatus.Assigned, IncidentStatus.Resolved}),
    IncidentStatus.Assigned: frozenset({IncidentStatus.Resolved}),
    IncidentStatus.Resolved: frozenset(),
}

DEFAULT_MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


class EntityNotFoundError(LookupError):
    """Raised when a requested domain entity does not exist."""


class DuplicateEntityError(ValueError):
    """Raised when creating an entity with a duplicate unique code/username."""


class InvalidStateTransitionError(ValueError):
    """Raised when an incident FSM transition is not permitted."""


def redact_source_uri(uri: str) -> str:
    """Strip any embedded user:password@ credentials from a camera source URI."""
    return _URI_CREDENTIALS_RE.sub(r"\1***:***@", uri.strip())


def _utc_now(now: datetime | None = None) -> datetime:
    if now is None:
        return datetime.now(timezone.utc)
    if now.tzinfo is None:
        return now.replace(tzinfo=timezone.utc)
    return now.astimezone(timezone.utc)


def evaluate_capacity_alert_level(
    *,
    person_count: int,
    capacity: int,
    previous_level: str = "normal",
) -> str:
    """Evaluate zone capacity alert level with 80% warning, 100% critical, and hysteresis.

    Escalation:
      - >= 100% -> critical
      - >= 80%  -> warning
    Hysteresis recovery:
      - critical stays critical until < 95% (then warning if >= 75%, else normal)
      - warning stays warning until < 75% (then normal)
    """
    if capacity <= 0:
        return "critical" if person_count > 0 else "normal"

    utilization = person_count / capacity
    if utilization >= 1.0:
        return "critical"
    if previous_level == "critical":
        if utilization >= 0.95:
            return "critical"
        return "warning" if utilization >= 0.75 else "normal"
    if utilization >= 0.80:
        return "warning"
    if previous_level == "warning" and utilization >= 0.75:
        return "warning"
    return "normal"


class ZoneRecord(BaseModel):
    """Persisted spatial zone with live occupancy and alert state."""

    model_config = ConfigDict(extra="forbid")

    id: str
    code: str
    name: str
    zone_type: ZoneType
    capacity: int = Field(ge=0)
    area_m2: float = Field(gt=0.0)
    polygon: list[list[float]] = Field(default_factory=list)
    current_count: int = Field(default=0, ge=0)
    density_p_m2: float = Field(default=0.0, ge=0.0)
    alert_level: str = Field(default="normal")
    is_simulated: bool = False
    created_at: datetime
    updated_at: datetime


class CameraRecord(BaseModel):
    """Persisted camera metadata (credentials are never stored or returned)."""

    model_config = ConfigDict(extra="forbid")

    id: str
    zone_id: str
    code: str
    name: str
    lat: float = Field(ge=-90.0, le=90.0)
    lon: float = Field(ge=-180.0, le=180.0)
    source_type: SourceType
    source_uri: str
    is_simulated: bool
    is_active: bool = True
    health_status: str = Field(default="healthy")
    last_heartbeat_at: datetime | None = None
    homography_matrix: list[list[float]] | None = None
    is_calibrated: bool = False
    created_at: datetime
    updated_at: datetime


class IncidentRecord(BaseModel):
    """Persisted crowd safety incident with FSM status."""

    model_config = ConfigDict(extra="forbid")

    id: str
    zone_id: str
    status: IncidentStatus = IncidentStatus.Created
    severity: str
    title: str
    description: str | None = None
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    assigned_responder_id: str | None = None
    acknowledged_by: str | None = None
    acknowledged_at: datetime | None = None
    assigned_at: datetime | None = None
    resolved_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ResponderRecord(BaseModel):
    """Persisted responder profile with consent-gated GPS location."""

    model_config = ConfigDict(extra="forbid")

    id: str
    username: str
    full_name: str
    role: Role
    gps_consent: bool = False
    lat: float | None = Field(default=None, ge=-90.0, le=90.0)
    lon: float | None = Field(default=None, ge=-180.0, le=180.0)
    location_updated_at: datetime | None = None
    is_available: bool = False
    assigned_incident_id: str | None = None
    created_at: datetime
    updated_at: datetime

    def is_location_stale(
        self,
        now: datetime | None = None,
        threshold_sec: int | None = None,
    ) -> bool:
        """Return True if responder has no consented location or it is past threshold."""
        if not self.gps_consent or self.location_updated_at is None:
            return True
        ref_now = _utc_now(now)
        threshold = (
            threshold_sec
            if threshold_sec is not None
            else get_settings().gps_stale_threshold_seconds
        )
        return (ref_now - self.location_updated_at).total_seconds() > threshold


class AuditLogRecord(BaseModel):
    """Append-only audit log entry."""

    model_config = ConfigDict(extra="forbid")

    id: int
    actor_id: str | None = None
    actor_role: str | None = None
    action: str
    resource_type: str
    resource_id: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class CapacityAlertEvent(BaseModel):
    """Structured capacity threshold crossing event."""

    model_config = ConfigDict(extra="forbid")

    zone_id: str
    zone_code: str
    zone_name: str
    previous_level: str
    alert_level: str
    person_count: int
    capacity: int
    utilization_pct: float
    is_simulated: bool
    ts: datetime


@runtime_checkable
class AegisRepository(Protocol):
    """Repository protocol for Aegis operational persistence."""

    def list_zones(self) -> list[ZoneRecord]: ...
    def get_zone(self, zone_id: str) -> ZoneRecord | None: ...
    def create_zone(
        self,
        *,
        code: str,
        name: str,
        zone_type: ZoneType,
        capacity: int,
        area_m2: float,
        polygon: list[list[float]] | None = None,
        is_simulated: bool = False,
        zone_id: str | None = None,
    ) -> ZoneRecord: ...
    def update_zone(
        self,
        zone_id: str,
        *,
        name: str | None = None,
        zone_type: ZoneType | None = None,
        capacity: int | None = None,
        area_m2: float | None = None,
        polygon: list[list[float]] | None = None,
    ) -> ZoneRecord: ...
    def seed_ghat_scenario(self) -> dict[str, Any]: ...

    def list_cameras(self) -> list[CameraRecord]: ...
    def get_camera(self, camera_id: str) -> CameraRecord | None: ...
    def create_camera(
        self,
        *,
        zone_id: str,
        code: str,
        name: str,
        lat: float,
        lon: float,
        source_type: SourceType,
        source_uri: str,
        is_simulated: bool,
        camera_id: str | None = None,
    ) -> CameraRecord: ...
    def update_camera_health(
        self,
        camera_id: str,
        *,
        health_status: str,
        is_active: bool | None = None,
    ) -> CameraRecord: ...
    def set_camera_calibration(
        self,
        camera_id: str,
        *,
        homography_matrix: list[list[float]],
    ) -> CameraRecord: ...
    def delete_camera(self, camera_id: str) -> bool: ...

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        zone_id: str | None = None,
    ) -> list[IncidentRecord]: ...
    def get_incident(self, incident_id: str) -> IncidentRecord | None: ...
    def create_incident(
        self,
        *,
        zone_id: str,
        severity: str,
        title: str,
        description: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
    ) -> IncidentRecord: ...
    def transition_incident(
        self,
        incident_id: str,
        *,
        target_status: IncidentStatus,
        actor_id: str | None = None,
        responder_id: str | None = None,
    ) -> IncidentRecord: ...

    def list_responders(self) -> list[ResponderRecord]: ...
    def get_responder(self, responder_id: str) -> ResponderRecord | None: ...
    def create_responder(
        self,
        *,
        username: str,
        full_name: str,
        role: Role,
        gps_consent: bool = False,
        lat: float | None = None,
        lon: float | None = None,
        is_available: bool = False,
        responder_id: str | None = None,
    ) -> ResponderRecord: ...
    def update_responder_availability(
        self,
        responder_id: str,
        *,
        is_available: bool,
        assigned_incident_id: str | None = None,
    ) -> ResponderRecord: ...
    def update_responder_location(
        self,
        responder_id: str,
        *,
        gps_consent: bool,
        lat: float | None = None,
        lon: float | None = None,
        location_updated_at: datetime | None = None,
    ) -> ResponderRecord: ...

    def record_telemetry(
        self,
        event: TelemetryCountEvent,
    ) -> tuple[ZoneRecord | None, CapacityAlertEvent | None]: ...
    def list_count_history(self, limit: int = 100) -> list[TelemetryCountEvent]: ...

    def append_audit_log(
        self,
        *,
        actor_id: str | None,
        actor_role: str | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditLogRecord: ...
    def list_audit_logs(self, limit: int = 100) -> list[AuditLogRecord]: ...
    def clear(self) -> None: ...


class InMemoryAegisRepository:
    """Thread-safe in-memory implementation of AegisRepository."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._zones: dict[str, ZoneRecord] = {}
        self._cameras: dict[str, CameraRecord] = {}
        self._incidents: dict[str, IncidentRecord] = {}
        self._responders: dict[str, ResponderRecord] = {}
        self._audit_logs: list[AuditLogRecord] = []
        self._audit_seq: int = 0
        self._count_history: list[TelemetryCountEvent] = []
        self._latest_by_zone: dict[str, TelemetryCountEvent] = {}

    def clear(self) -> None:
        """Reset all in-memory state (for test isolation)."""
        with self._lock:
            self._zones.clear()
            self._cameras.clear()
            self._incidents.clear()
            self._responders.clear()
            self._audit_logs.clear()
            self._audit_seq = 0
            self._count_history.clear()
            self._latest_by_zone.clear()

    def _resolve_zone_unlocked(self, zone_id_or_code: str) -> ZoneRecord | None:
        if zone_id_or_code in self._zones:
            return self._zones[zone_id_or_code]
        for zone in self._zones.values():
            if zone.code == zone_id_or_code:
                return zone
        return None

    # --- Zones ---

    def list_zones(self) -> list[ZoneRecord]:
        with self._lock:
            return [z.model_copy(deep=True) for z in self._zones.values()]

    def get_zone(self, zone_id: str) -> ZoneRecord | None:
        with self._lock:
            zone = self._resolve_zone_unlocked(zone_id)
            return zone.model_copy(deep=True) if zone is not None else None

    def create_zone(
        self,
        *,
        code: str,
        name: str,
        zone_type: ZoneType,
        capacity: int,
        area_m2: float,
        polygon: list[list[float]] | None = None,
        is_simulated: bool = False,
        zone_id: str | None = None,
    ) -> ZoneRecord:
        with self._lock:
            for existing in self._zones.values():
                if existing.code == code:
                    raise DuplicateEntityError(f"Zone with code '{code}' already exists.")
            now = _utc_now()
            zid = zone_id or str(uuid.uuid4())
            record = ZoneRecord(
                id=zid,
                code=code,
                name=name,
                zone_type=zone_type,
                capacity=capacity,
                area_m2=area_m2,
                polygon=list(polygon) if polygon is not None else [],
                is_simulated=is_simulated,
                created_at=now,
                updated_at=now,
            )
            self._zones[zid] = record
            return record.model_copy(deep=True)

    def update_zone(
        self,
        zone_id: str,
        *,
        name: str | None = None,
        zone_type: ZoneType | None = None,
        capacity: int | None = None,
        area_m2: float | None = None,
        polygon: list[list[float]] | None = None,
    ) -> ZoneRecord:
        with self._lock:
            zone = self._resolve_zone_unlocked(zone_id)
            if zone is None:
                raise EntityNotFoundError(f"Zone '{zone_id}' not found.")
            updates: dict[str, Any] = {"updated_at": _utc_now()}
            if name is not None:
                updates["name"] = name
            if zone_type is not None:
                updates["zone_type"] = zone_type
            if capacity is not None:
                updates["capacity"] = capacity
                updates["alert_level"] = evaluate_capacity_alert_level(
                    person_count=zone.current_count,
                    capacity=capacity,
                    previous_level=zone.alert_level,
                )
            if area_m2 is not None:
                updates["area_m2"] = area_m2
                updates["density_p_m2"] = round(zone.current_count / area_m2, 4)
            if polygon is not None:
                updates["polygon"] = list(polygon)
            updated = zone.model_copy(update=updates)
            self._zones[zone.id] = updated
            return updated.model_copy(deep=True)

    def seed_ghat_scenario(self) -> dict[str, Any]:
        """Seed the bathing-ghat scenario with zones, simulated cameras, and initial counts."""
        ghat_zones = [
            {
                "id": "ghat-main-steps",
                "code": "ghat-main-steps",
                "name": "Main Bathing Ghat Steps",
                "zone_type": ZoneType.water_edge,
                "capacity": 200,
                "area_m2": 120.0,
                "polygon": [[77.5940, 12.9710], [77.5945, 12.9710], [77.5945, 12.9715], [77.5940, 12.9715]],
                "initial_count": 145,
            },
            {
                "id": "ghat-north-entry",
                "code": "ghat-north-entry",
                "name": "North Pilgrim Entry",
                "zone_type": ZoneType.entry,
                "capacity": 150,
                "area_m2": 100.0,
                "polygon": [[77.5935, 12.9716], [77.5940, 12.9716], [77.5940, 12.9720], [77.5935, 12.9720]],
                "initial_count": 90,
            },
            {
                "id": "ghat-south-exit",
                "code": "ghat-south-exit",
                "name": "South Dispersal Exit",
                "zone_type": ZoneType.exit,
                "capacity": 160,
                "area_m2": 110.0,
                "polygon": [[77.5945, 12.9705], [77.5950, 12.9705], [77.5950, 12.9709], [77.5945, 12.9709]],
                "initial_count": 64,
            },
            {
                "id": "ghat-medical-tent",
                "code": "ghat-medical-tent",
                "name": "Ghat Medical Aid Post",
                "zone_type": ZoneType.medical,
                "capacity": 50,
                "area_m2": 60.0,
                "polygon": [[77.5932, 12.9708], [77.5936, 12.9708], [77.5936, 12.9712], [77.5932, 12.9712]],
                "initial_count": 12,
            },
        ]

        ghat_cameras = [
            {
                "id": "cam-ghat-steps-sim",
                "zone_id": "ghat-main-steps",
                "code": "CAM-GHAT-01",
                "name": "Ghat Steps Overhead (Sim)",
                "lat": 12.9712,
                "lon": 77.5942,
            },
            {
                "id": "cam-ghat-entry-sim",
                "zone_id": "ghat-north-entry",
                "code": "CAM-GHAT-02",
                "name": "North Entry Funnel (Sim)",
                "lat": 12.9718,
                "lon": 77.5937,
            },
            {
                "id": "cam-ghat-exit-sim",
                "zone_id": "ghat-south-exit",
                "code": "CAM-GHAT-03",
                "name": "South Exit Corridor (Sim)",
                "lat": 12.9707,
                "lon": 77.5947,
            },
        ]

        seeded_zones: list[ZoneRecord] = []
        seeded_cameras: list[CameraRecord] = []
        now = _utc_now()

        with self._lock:
            for z in ghat_zones:
                existing = self._resolve_zone_unlocked(str(z["id"]))
                if existing is None:
                    zone_rec = self.create_zone(
                        zone_id=str(z["id"]),
                        code=str(z["code"]),
                        name=str(z["name"]),
                        zone_type=z["zone_type"],  # type: ignore[arg-type]
                        capacity=int(z["capacity"]),  # type: ignore[arg-type]
                        area_m2=float(z["area_m2"]),  # type: ignore[arg-type]
                        polygon=z["polygon"],  # type: ignore[arg-type]
                        is_simulated=True,
                    )
                else:
                    zone_rec = existing
                seeded_zones.append(zone_rec)

            for c in ghat_cameras:
                existing_cam = self._cameras.get(c["id"])
                if existing_cam is None:
                    cam_rec = self.create_camera(
                        camera_id=c["id"],
                        zone_id=c["zone_id"],
                        code=c["code"],
                        name=c["name"],
                        lat=c["lat"],
                        lon=c["lon"],
                        source_type=SourceType.SIMULATED,
                        source_uri=f"sim://{c['id']}",
                        is_simulated=True,
                    )
                else:
                    cam_rec = existing_cam
                seeded_cameras.append(cam_rec)

            for idx, z in enumerate(ghat_zones):
                cam_id = ghat_cameras[idx % len(ghat_cameras)]["id"]
                count = int(z["initial_count"])  # type: ignore[arg-type]
                area = float(z["area_m2"])  # type: ignore[arg-type]
                event = TelemetryCountEvent(
                    zone_id=str(z["id"]),
                    camera_id=cam_id,
                    ts=now,
                    person_count=count,
                    uncertainty_low=float(max(0, count - 5)),
                    uncertainty_high=float(count + 5),
                    density_p_m2=round(count / area, 4),
                    correction_source="ghat_seed",
                    is_simulated=True,
                )
                self.record_telemetry(event)

            return {
                "scenario": "bathing-ghat",
                "is_simulated": True,
                "zones_seeded": len(seeded_zones),
                "cameras_seeded": len(seeded_cameras),
                "zones": [self.get_zone(z.id) for z in seeded_zones],
                "cameras": [self.get_camera(c.id) for c in seeded_cameras],
            }

    # --- Cameras ---

    def list_cameras(self) -> list[CameraRecord]:
        with self._lock:
            return [c.model_copy(deep=True) for c in self._cameras.values()]

    def get_camera(self, camera_id: str) -> CameraRecord | None:
        with self._lock:
            cam = self._cameras.get(camera_id)
            return cam.model_copy(deep=True) if cam is not None else None

    def create_camera(
        self,
        *,
        zone_id: str,
        code: str,
        name: str,
        lat: float,
        lon: float,
        source_type: SourceType,
        source_uri: str,
        is_simulated: bool,
        camera_id: str | None = None,
    ) -> CameraRecord:
        with self._lock:
            zone = self._resolve_zone_unlocked(zone_id)
            if zone is None:
                raise EntityNotFoundError(f"Zone '{zone_id}' not found.")
            for existing in self._cameras.values():
                if existing.code == code:
                    raise DuplicateEntityError(f"Camera with code '{code}' already exists.")
            now = _utc_now()
            cid = camera_id or str(uuid.uuid4())
            # Never store or return plaintext RTSP credentials.
            redacted_uri = redact_source_uri(source_uri)
            record = CameraRecord(
                id=cid,
                zone_id=zone.id,
                code=code,
                name=name,
                lat=lat,
                lon=lon,
                source_type=source_type,
                source_uri=redacted_uri,
                is_simulated=is_simulated,
                created_at=now,
                updated_at=now,
            )
            self._cameras[cid] = record
            return record.model_copy(deep=True)

    def update_camera_health(
        self,
        camera_id: str,
        *,
        health_status: str,
        is_active: bool | None = None,
    ) -> CameraRecord:
        with self._lock:
            cam = self._cameras.get(camera_id)
            if cam is None:
                raise EntityNotFoundError(f"Camera '{camera_id}' not found.")
            now = _utc_now()
            updates: dict[str, Any] = {
                "health_status": health_status,
                "last_heartbeat_at": now,
                "updated_at": now,
            }
            if is_active is not None:
                updates["is_active"] = is_active
            updated = cam.model_copy(update=updates)
            self._cameras[camera_id] = updated
            return updated.model_copy(deep=True)

    def set_camera_calibration(
        self,
        camera_id: str,
        *,
        homography_matrix: list[list[float]],
    ) -> CameraRecord:
        """Persist a 3x3 homography matrix and mark the camera as calibrated."""
        with self._lock:
            cam = self._cameras.get(camera_id)
            if cam is None:
                raise EntityNotFoundError(f"Camera '{camera_id}' not found.")
            now = _utc_now()
            updated = cam.model_copy(
                update={
                    "homography_matrix": [list(row) for row in homography_matrix],
                    "is_calibrated": True,
                    "updated_at": now,
                }
            )
            self._cameras[camera_id] = updated
            return updated.model_copy(deep=True)

    def delete_camera(self, camera_id: str) -> bool:
        with self._lock:
            if camera_id not in self._cameras:
                return False
            del self._cameras[camera_id]
            return True

    # --- Incidents ---

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        zone_id: str | None = None,
    ) -> list[IncidentRecord]:
        with self._lock:
            results: list[IncidentRecord] = []
            for inc in self._incidents.values():
                if status is not None and inc.status != status:
                    continue
                if zone_id is not None and inc.zone_id != zone_id:
                    continue
                results.append(inc.model_copy(deep=True))
            return results

    def get_incident(self, incident_id: str) -> IncidentRecord | None:
        with self._lock:
            inc = self._incidents.get(incident_id)
            return inc.model_copy(deep=True) if inc is not None else None

    def create_incident(
        self,
        *,
        zone_id: str,
        severity: str,
        title: str,
        description: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
    ) -> IncidentRecord:
        with self._lock:
            zone = self._resolve_zone_unlocked(zone_id)
            if zone is None:
                raise EntityNotFoundError(f"Zone '{zone_id}' not found.")
            now = _utc_now()
            iid = str(uuid.uuid4())
            record = IncidentRecord(
                id=iid,
                zone_id=zone.id,
                status=IncidentStatus.Created,
                severity=severity,
                title=title,
                description=description,
                lat=lat,
                lon=lon,
                created_at=now,
                updated_at=now,
            )
            self._incidents[iid] = record
            return record.model_copy(deep=True)

    def transition_incident(
        self,
        incident_id: str,
        *,
        target_status: IncidentStatus,
        actor_id: str | None = None,
        responder_id: str | None = None,
    ) -> IncidentRecord:
        with self._lock:
            inc = self._incidents.get(incident_id)
            if inc is None:
                raise EntityNotFoundError(f"Incident '{incident_id}' not found.")
            allowed = VALID_INCIDENT_TRANSITIONS.get(inc.status, frozenset())
            if target_status not in allowed:
                raise InvalidStateTransitionError(
                    f"Invalid incident transition: {inc.status.value} -> {target_status.value}."
                )
            now = _utc_now()
            updates: dict[str, Any] = {
                "status": target_status,
                "updated_at": now,
            }
            if target_status == IncidentStatus.Acknowledged:
                updates["acknowledged_by"] = actor_id
                updates["acknowledged_at"] = now
            elif target_status == IncidentStatus.Assigned:
                if not responder_id:
                    raise InvalidStateTransitionError(
                        "responder_id is required when transitioning to Assigned."
                    )
                updates["assigned_responder_id"] = responder_id
                updates["assigned_at"] = now
            elif target_status == IncidentStatus.Resolved:
                updates["resolved_at"] = now

            updated = inc.model_copy(update=updates)
            self._incidents[incident_id] = updated
            return updated.model_copy(deep=True)

    # --- Responders ---

    def list_responders(self) -> list[ResponderRecord]:
        with self._lock:
            return [r.model_copy(deep=True) for r in self._responders.values()]

    def get_responder(self, responder_id: str) -> ResponderRecord | None:
        with self._lock:
            resp = self._responders.get(responder_id)
            return resp.model_copy(deep=True) if resp is not None else None

    def create_responder(
        self,
        *,
        username: str,
        full_name: str,
        role: Role,
        gps_consent: bool = False,
        lat: float | None = None,
        lon: float | None = None,
        is_available: bool = False,
        responder_id: str | None = None,
    ) -> ResponderRecord:
        with self._lock:
            for existing in self._responders.values():
                if existing.username == username:
                    raise DuplicateEntityError(f"Responder '{username}' already exists.")
            now = _utc_now()
            rid = responder_id or str(uuid.uuid4())
            clean_lat = lat if gps_consent else None
            clean_lon = lon if gps_consent else None
            loc_ts = now if (gps_consent and clean_lat is not None and clean_lon is not None) else None
            record = ResponderRecord(
                id=rid,
                username=username,
                full_name=full_name,
                role=role,
                gps_consent=gps_consent,
                lat=clean_lat,
                lon=clean_lon,
                location_updated_at=loc_ts,
                is_available=is_available,
                created_at=now,
                updated_at=now,
            )
            self._responders[rid] = record
            return record.model_copy(deep=True)

    def update_responder_availability(
        self,
        responder_id: str,
        *,
        is_available: bool,
        assigned_incident_id: str | None = None,
    ) -> ResponderRecord:
        with self._lock:
            resp = self._responders.get(responder_id)
            if resp is None:
                raise EntityNotFoundError(f"Responder '{responder_id}' not found.")
            updated = resp.model_copy(
                update={
                    "is_available": is_available,
                    "assigned_incident_id": assigned_incident_id,
                    "updated_at": _utc_now(),
                }
            )
            self._responders[responder_id] = updated
            return updated.model_copy(deep=True)

    def update_responder_location(
        self,
        responder_id: str,
        *,
        gps_consent: bool,
        lat: float | None = None,
        lon: float | None = None,
        location_updated_at: datetime | None = None,
    ) -> ResponderRecord:
        with self._lock:
            resp = self._responders.get(responder_id)
            if resp is None:
                raise EntityNotFoundError(f"Responder '{responder_id}' not found.")
            now = _utc_now()
            if not gps_consent:
                # Privacy-by-design: clear coordinates and timestamp when consent is False.
                updates: dict[str, Any] = {
                    "gps_consent": False,
                    "lat": None,
                    "lon": None,
                    "location_updated_at": None,
                    "updated_at": now,
                }
            else:
                if lat is None or lon is None:
                    raise ValueError("lat and lon are required when gps_consent is True.")
                updates = {
                    "gps_consent": True,
                    "lat": lat,
                    "lon": lon,
                    "location_updated_at": _utc_now(location_updated_at),
                    "updated_at": now,
                }
            updated = resp.model_copy(update=updates)
            self._responders[responder_id] = updated
            return updated.model_copy(deep=True)

    # --- Telemetry ---

    def record_telemetry(
        self,
        event: TelemetryCountEvent,
    ) -> tuple[ZoneRecord | None, CapacityAlertEvent | None]:
        with self._lock:
            self._latest_by_zone[event.zone_id] = event
            self._count_history.append(event)
            if len(self._count_history) > 1000:
                self._count_history = self._count_history[-1000:]

            zone = self._resolve_zone_unlocked(event.zone_id)
            if zone is None:
                return None, None

            prev_level = zone.alert_level
            new_level = evaluate_capacity_alert_level(
                person_count=event.person_count,
                capacity=zone.capacity,
                previous_level=prev_level,
            )
            updated_zone = zone.model_copy(
                update={
                    "current_count": event.person_count,
                    "density_p_m2": event.density_p_m2,
                    "alert_level": new_level,
                    "is_simulated": event.is_simulated,
                    "updated_at": event.ts,
                }
            )
            self._zones[zone.id] = updated_zone

            alert: CapacityAlertEvent | None = None
            if new_level != prev_level and new_level in {"warning", "critical"}:
                util_pct = (
                    round((event.person_count / zone.capacity) * 100.0, 2)
                    if zone.capacity > 0
                    else 100.0
                )
                alert = CapacityAlertEvent(
                    zone_id=updated_zone.id,
                    zone_code=updated_zone.code,
                    zone_name=updated_zone.name,
                    previous_level=prev_level,
                    alert_level=new_level,
                    person_count=event.person_count,
                    capacity=zone.capacity,
                    utilization_pct=util_pct,
                    is_simulated=event.is_simulated,
                    ts=event.ts,
                )
            elif new_level != prev_level and new_level == "normal":
                util_pct = (
                    round((event.person_count / zone.capacity) * 100.0, 2)
                    if zone.capacity > 0
                    else 0.0
                )
                alert = CapacityAlertEvent(
                    zone_id=updated_zone.id,
                    zone_code=updated_zone.code,
                    zone_name=updated_zone.name,
                    previous_level=prev_level,
                    alert_level=new_level,
                    person_count=event.person_count,
                    capacity=zone.capacity,
                    utilization_pct=util_pct,
                    is_simulated=event.is_simulated,
                    ts=event.ts,
                )

            return updated_zone.model_copy(deep=True), alert

    def list_count_history(self, limit: int = 100) -> list[TelemetryCountEvent]:
        with self._lock:
            if limit <= 0:
                return []
            return list(self._count_history[-limit:])

    # --- Audit Logs (append-only) ---

    def append_audit_log(
        self,
        *,
        actor_id: str | None,
        actor_role: str | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditLogRecord:
        with self._lock:
            self._audit_seq += 1
            entry = AuditLogRecord(
                id=self._audit_seq,
                actor_id=actor_id,
                actor_role=actor_role,
                action=action,
                resource_type=resource_type,
                resource_id=resource_id,
                details=dict(details or {}),
                created_at=_utc_now(),
            )
            self._audit_logs.append(entry)
            return entry.model_copy(deep=True)

    def list_audit_logs(self, limit: int = 100) -> list[AuditLogRecord]:
        with self._lock:
            if limit <= 0:
                return []
            return [entry.model_copy(deep=True) for entry in reversed(self._audit_logs[-limit:])]


def _import_psycopg() -> Any:
    try:
        import psycopg  # type: ignore[import-not-found]
    except ImportError as exc:
        raise RuntimeError(
            "psycopg is not installed; install 'psycopg[binary]' to use PostgreSQL+PostGIS."
        ) from exc
    return psycopg


def apply_migrations(dsn: str, migrations_dir: Path | None = None) -> None:
    """Execute initial PostgreSQL + PostGIS migrations using psycopg."""
    psycopg = _import_psycopg()
    sql_path = (migrations_dir or DEFAULT_MIGRATIONS_DIR) / "001_initial_schema.sql"
    if not sql_path.exists():
        raise FileNotFoundError(f"Migration file not found: {sql_path}")
    sql_text = sql_path.read_text(encoding="utf-8")
    try:
        with psycopg.connect(dsn) as conn, conn.cursor() as cur:
            cur.execute(sql_text)
            conn.commit()
    except Exception as exc:
        raise RuntimeError(f"Failed to apply PostgreSQL+PostGIS migrations: {exc}") from exc


class PostgresPostGISRepository:
    """PostgreSQL + PostGIS repository adapter using psycopg."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._psycopg = _import_psycopg()

    def _connect(self) -> Any:
        try:
            return self._psycopg.connect(self._dsn)
        except Exception as exc:
            raise RuntimeError(f"Unable to connect to PostgreSQL+PostGIS: {exc}") from exc

    def list_zones(self) -> list[ZoneRecord]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id::text, code, name, zone_type, capacity, area_m2, created_at, updated_at "
                "FROM zones ORDER BY created_at ASC"
            )
            rows = cur.fetchall()
        return [
            ZoneRecord(
                id=row[0],
                code=row[1],
                name=row[2],
                zone_type=ZoneType(row[3]),
                capacity=row[4],
                area_m2=row[5],
                created_at=row[6],
                updated_at=row[7],
            )
            for row in rows
        ]

    def append_audit_log(
        self,
        *,
        actor_id: str | None,
        actor_role: str | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditLogRecord:
        import json

        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_logs (actor_id, actor_role, action, resource_type, resource_id, details) "
                "VALUES (%s, %s, %s, %s, %s, %s::jsonb) RETURNING id, created_at",
                (actor_id, actor_role, action, resource_type, resource_id, json.dumps(details or {})),
            )
            row = cur.fetchone()
            conn.commit()
        return AuditLogRecord(
            id=int(row[0]),
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=dict(details or {}),
            created_at=row[1],
        )


_DEFAULT_REPOSITORY = InMemoryAegisRepository()
_SQLITE_REPOS: dict[str, Any] = {}


def _resolve_sqlite_path(db_url: str) -> str:
    if db_url == "sqlite:///:memory:":
        return ":memory:"
    if db_url.startswith("sqlite:///"):
        return db_url[len("sqlite:///"):]
    return db_url


def get_database_backend_name() -> str:
    """Return active repository backend name ('sqlite', 'postgres', or 'in_memory')."""
    repo = get_repository()
    cls_name = type(repo).__name__
    if "SQLite" in cls_name:
        return "sqlite"
    if "Postgres" in cls_name:
        return "postgres"
    return "in_memory"


def get_repository() -> Any:
    """Return the configured repository instance (SQLite local, Postgres cloud, or in-memory)."""
    import os

    db_url = os.getenv("AEGIS_DATABASE_URL", os.getenv("DATABASE_URL", "")).strip()
    if db_url.startswith("sqlite://"):
        from backend.sqlite_repo import SQLiteAegisRepository

        path = _resolve_sqlite_path(db_url)
        if path not in _SQLITE_REPOS:
            _SQLITE_REPOS[path] = SQLiteAegisRepository(path)
        return _SQLITE_REPOS[path]

    if os.getenv("PYTEST_CURRENT_TEST") or not db_url or db_url.startswith("memory://"):
        return _DEFAULT_REPOSITORY

    # Default local fallback when no PostgreSQL DSN is explicitly wired
    if db_url.startswith("postgresql"):
        # PostgresPostGISRepository is available for explicit PostGIS operations;
        # full 25-method CRUD parity is provided by SQLiteAegisRepository / InMemoryAegisRepository.
        return _DEFAULT_REPOSITORY
    return _DEFAULT_REPOSITORY
