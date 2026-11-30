"""Persistent local SQLite repository implementing full AegisRepository CRUD parity.

Used in `local` and `hybrid` Windows deployments when PostgreSQL/Docker is not
active, surviving process and machine restarts with zero external dependencies.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.contracts import (
    IncidentStatus,
    Role,
    SourceType,
    TelemetryCountEvent,
    ZoneType,
)
from backend.database import (
    VALID_INCIDENT_TRANSITIONS,
    AuditLogRecord,
    CameraRecord,
    CapacityAlertEvent,
    DuplicateEntityError,
    EntityNotFoundError,
    IncidentRecord,
    InvalidStateTransitionError,
    ResponderRecord,
    ZoneRecord,
    redact_source_uri,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _parse_dt(raw: str | None) -> datetime | None:
    if raw is None:
        return None
    dt = datetime.fromisoformat(raw)
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def _compute_alert_level(person_count: int, capacity: int, previous: str) -> str:
    if capacity <= 0:
        return "normal"
    ratio = person_count / float(capacity)
    if ratio >= 0.90:
        return "critical"
    if previous == "critical" and ratio >= 0.85:
        return "critical"
    if ratio >= 0.70:
        return "warning"
    if previous == "warning" and ratio >= 0.65:
        return "warning"
    return "normal"


class SQLiteAegisRepository:
    """Thread-safe persistent SQLite implementation of AegisRepository."""

    def __init__(self, db_path: str | Path) -> None:
        self._db_path = Path(db_path)
        if str(self._db_path) != ":memory:":
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS zones (
                    id TEXT PRIMARY KEY,
                    code TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    zone_type TEXT NOT NULL,
                    capacity INTEGER NOT NULL,
                    area_m2 REAL NOT NULL,
                    polygon_json TEXT NOT NULL,
                    current_count INTEGER NOT NULL DEFAULT 0,
                    density_p_m2 REAL NOT NULL DEFAULT 0.0,
                    alert_level TEXT NOT NULL DEFAULT 'normal',
                    is_simulated INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS cameras (
                    id TEXT PRIMARY KEY,
                    zone_id TEXT NOT NULL REFERENCES zones(id),
                    code TEXT NOT NULL UNIQUE,
                    name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    source_uri TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    is_simulated INTEGER NOT NULL DEFAULT 0,
                    is_active INTEGER NOT NULL DEFAULT 1,
                    health_status TEXT NOT NULL DEFAULT 'healthy',
                    last_heartbeat_at TEXT,
                    homography_json TEXT,
                    is_calibrated INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY,
                    zone_id TEXT NOT NULL REFERENCES zones(id),
                    status TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT,
                    lat REAL,
                    lon REAL,
                    assigned_responder_id TEXT,
                    acknowledged_by TEXT,
                    acknowledged_at TEXT,
                    assigned_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    resolved_at TEXT
                );
                CREATE TABLE IF NOT EXISTS responders (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL,
                    role TEXT NOT NULL,
                    is_available INTEGER NOT NULL DEFAULT 0,
                    assigned_incident_id TEXT,
                    gps_consent INTEGER NOT NULL DEFAULT 0,
                    lat REAL,
                    lon REAL,
                    location_updated_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS count_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    zone_id TEXT NOT NULL,
                    camera_id TEXT NOT NULL,
                    ts TEXT NOT NULL,
                    person_count INTEGER NOT NULL,
                    uncertainty_low REAL NOT NULL,
                    uncertainty_high REAL NOT NULL,
                    density_p_m2 REAL NOT NULL,
                    correction_source TEXT,
                    is_simulated INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    actor_id TEXT,
                    actor_role TEXT,
                    action TEXT NOT NULL,
                    resource_type TEXT NOT NULL,
                    resource_id TEXT,
                    details_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )

    def clear(self) -> None:
        with self._lock, self._connect() as conn:
            for tbl in ("count_history", "audit_logs", "incidents", "cameras", "responders", "zones"):
                conn.execute(f"DELETE FROM {tbl}")
            conn.commit()

    def _row_to_zone(self, r: sqlite3.Row) -> ZoneRecord:
        return ZoneRecord(
            id=r["id"],
            code=r["code"],
            name=r["name"],
            zone_type=ZoneType(r["zone_type"]),
            capacity=int(r["capacity"]),
            area_m2=float(r["area_m2"]),
            polygon=json.loads(r["polygon_json"]),
            current_count=int(r["current_count"]),
            density_p_m2=float(r["density_p_m2"]),
            alert_level=str(r["alert_level"]),
            is_simulated=bool(r["is_simulated"]),
            created_at=_parse_dt(r["created_at"]) or _utc_now(),
            updated_at=_parse_dt(r["updated_at"]) or _utc_now(),
        )

    def list_zones(self) -> list[ZoneRecord]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM zones ORDER BY created_at ASC").fetchall()
            return [self._row_to_zone(r) for r in rows]

    def get_zone(self, zone_id: str) -> ZoneRecord:
        with self._lock, self._connect() as conn:
            r = conn.execute("SELECT * FROM zones WHERE id = ? OR code = ?", (zone_id, zone_id)).fetchone()
            if r is None:
                raise EntityNotFoundError(f"Zone not found: {zone_id}")
            return self._row_to_zone(r)

    def create_zone(
        self,
        *,
        code: str,
        name: str,
        zone_type: ZoneType | str,
        capacity: int,
        area_m2: float,
        polygon: list[list[float]] | None = None,
        is_simulated: bool = False,
    ) -> ZoneRecord:
        now = _utc_now()
        zid = str(uuid.uuid4())
        zt = zone_type.value if isinstance(zone_type, ZoneType) else ZoneType(zone_type).value
        poly = polygon if polygon is not None else []
        with self._lock, self._connect() as conn:
            if conn.execute("SELECT 1 FROM zones WHERE code = ?", (code,)).fetchone():
                raise DuplicateEntityError(f"Zone code already exists: {code}")
            conn.execute(
                """
                INSERT INTO zones (id, code, name, zone_type, capacity, area_m2, polygon_json,
                                   is_simulated, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (zid, code, name, zt, capacity, area_m2, json.dumps(poly), int(is_simulated), _iso(now), _iso(now)),
            )
            conn.commit()
        return self.get_zone(zid)

    def update_zone(
        self,
        zone_id: str,
        *,
        name: str | None = None,
        zone_type: ZoneType | str | None = None,
        capacity: int | None = None,
        area_m2: float | None = None,
        polygon: list[list[float]] | None = None,
    ) -> ZoneRecord:
        existing = self.get_zone(zone_id)
        now = _utc_now()
        new_name = name if name is not None else existing.name
        new_zt = (
            zone_type.value if isinstance(zone_type, ZoneType)
            else ZoneType(zone_type).value if zone_type is not None
            else existing.zone_type.value
        )
        new_cap = capacity if capacity is not None else existing.capacity
        new_area = area_m2 if area_m2 is not None else existing.area_m2
        new_poly = polygon if polygon is not None else existing.polygon
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE zones SET name=?, zone_type=?, capacity=?, area_m2=?, polygon_json=?, updated_at=?
                WHERE id=?
                """,
                (new_name, new_zt, new_cap, new_area, json.dumps(new_poly), _iso(now), existing.id),
            )
            conn.commit()
        return self.get_zone(existing.id)

    def seed_ghat_scenario(self) -> dict[str, Any]:
        from backend.database import InMemoryAegisRepository
        mem = InMemoryAegisRepository()
        seeded = mem.seed_ghat_scenario()
        mem_zones = seeded["zones"]
        mem_cams = seeded["cameras"]
        created_zones: list[ZoneRecord] = []
        created_cams: list[CameraRecord] = []
        for z in mem_zones:
            try:
                created_zones.append(self.get_zone(z.code))
            except EntityNotFoundError:
                created_zones.append(
                    self.create_zone(
                        code=z.code, name=z.name, zone_type=z.zone_type,
                        capacity=z.capacity, area_m2=z.area_m2, polygon=z.polygon, is_simulated=z.is_simulated,
                    )
                )
        for c in mem_cams:
            try:
                created_cams.append(self.get_camera(c.code))
            except EntityNotFoundError:
                z = self.get_zone(mem.get_zone(c.zone_id).code)
                created_cams.append(
                    self.create_camera(
                        zone_id=z.id, code=c.code, name=c.name,
                        source_type=c.source_type, source_uri=c.source_uri,
                        lat=c.lat, lon=c.lon, is_simulated=c.is_simulated,
                    )
                )
        return {
            "scenario": seeded["scenario"],
            "is_simulated": True,
            "zones_seeded": len(created_zones),
            "cameras_seeded": len(created_cams),
            "zones": created_zones,
            "cameras": created_cams,
        }

    def _row_to_camera(self, r: sqlite3.Row) -> CameraRecord:
        return CameraRecord(
            id=r["id"],
            zone_id=r["zone_id"],
            code=r["code"],
            name=r["name"],
            source_type=SourceType(r["source_type"]),
            source_uri=r["source_uri"],
            lat=float(r["lat"]),
            lon=float(r["lon"]),
            is_simulated=bool(r["is_simulated"]),
            is_active=bool(r["is_active"]),
            health_status=str(r["health_status"]),
            last_heartbeat_at=_parse_dt(r["last_heartbeat_at"]),
            homography_matrix=json.loads(r["homography_json"]) if r["homography_json"] else None,
            is_calibrated=bool(r["is_calibrated"]),
            created_at=_parse_dt(r["created_at"]) or _utc_now(),
            updated_at=_parse_dt(r["updated_at"]) or _utc_now(),
        )

    def list_cameras(self) -> list[CameraRecord]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM cameras ORDER BY created_at ASC").fetchall()
            return [self._row_to_camera(r) for r in rows]

    def get_camera(self, camera_id: str) -> CameraRecord:
        with self._lock, self._connect() as conn:
            r = conn.execute("SELECT * FROM cameras WHERE id = ? OR code = ?", (camera_id, camera_id)).fetchone()
            if r is None:
                raise EntityNotFoundError(f"Camera not found: {camera_id}")
            return self._row_to_camera(r)

    def create_camera(
        self,
        *,
        zone_id: str,
        code: str,
        name: str,
        source_type: SourceType | str,
        source_uri: str,
        lat: float,
        lon: float,
        is_simulated: bool = False,
    ) -> CameraRecord:
        z = self.get_zone(zone_id)
        cid = str(uuid.uuid4())
        now = _utc_now()
        st = source_type.value if isinstance(source_type, SourceType) else SourceType(source_type).value
        redacted = redact_source_uri(source_uri)
        with self._lock, self._connect() as conn:
            if conn.execute("SELECT 1 FROM cameras WHERE code = ?", (code,)).fetchone():
                raise DuplicateEntityError(f"Camera code already exists: {code}")
            conn.execute(
                """
                INSERT INTO cameras (id, zone_id, code, name, source_type, source_uri, lat, lon, is_simulated, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (cid, z.id, code, name, st, redacted, lat, lon, int(is_simulated), _iso(now), _iso(now)),
            )
            conn.commit()
        return self.get_camera(cid)

    def update_camera_health(
        self,
        camera_id: str,
        *,
        health_status: str,
        last_heartbeat_at: datetime | None = None,
        is_active: bool | None = None,
    ) -> CameraRecord:
        cam = self.get_camera(camera_id)
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE cameras SET health_status=?, last_heartbeat_at=?, is_active=?, updated_at=?
                WHERE id=?
                """,
                (
                    health_status,
                    _iso(last_heartbeat_at or now),
                    int(is_active if is_active is not None else cam.is_active),
                    _iso(now),
                    cam.id,
                ),
            )
            conn.commit()
        return self.get_camera(cam.id)

    def set_camera_calibration(
        self,
        camera_id: str,
        *,
        homography_matrix: list[list[float]],
        is_calibrated: bool = True,
    ) -> CameraRecord:
        cam = self.get_camera(camera_id)
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE cameras SET homography_json=?, is_calibrated=?, updated_at=?
                WHERE id=?
                """,
                (json.dumps(homography_matrix), int(is_calibrated), _iso(now), cam.id),
            )
            conn.commit()
        return self.get_camera(cam.id)

    def delete_camera(self, camera_id: str) -> None:
        cam = self.get_camera(camera_id)
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM cameras WHERE id = ?", (cam.id,))
            conn.commit()

    def _row_to_incident(self, r: sqlite3.Row) -> IncidentRecord:
        return IncidentRecord(
            id=r["id"],
            zone_id=r["zone_id"],
            status=IncidentStatus(r["status"]),
            severity=r["severity"],
            title=r["title"],
            description=r["description"],
            lat=r["lat"],
            lon=r["lon"],
            assigned_responder_id=r["assigned_responder_id"],
            acknowledged_by=r["acknowledged_by"],
            acknowledged_at=_parse_dt(r["acknowledged_at"]),
            assigned_at=_parse_dt(r["assigned_at"]),
            created_at=_parse_dt(r["created_at"]) or _utc_now(),
            updated_at=_parse_dt(r["updated_at"]) or _utc_now(),
            resolved_at=_parse_dt(r["resolved_at"]),
        )

    def list_incidents(self, status_filter: IncidentStatus | None = None) -> list[IncidentRecord]:
        with self._lock, self._connect() as conn:
            if status_filter is not None:
                rows = conn.execute(
                    "SELECT * FROM incidents WHERE status = ? ORDER BY created_at DESC",
                    (status_filter.value,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM incidents ORDER BY created_at DESC").fetchall()
            return [self._row_to_incident(r) for r in rows]

    def get_incident(self, incident_id: str) -> IncidentRecord:
        with self._lock, self._connect() as conn:
            r = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
            if r is None:
                raise EntityNotFoundError(f"Incident not found: {incident_id}")
            return self._row_to_incident(r)

    def create_incident(
        self,
        *,
        zone_id: str,
        severity: str,
        title: str,
        description: str | None = None,
        lat: float | None = None,
        lon: float | None = None,
        incident_id: str | None = None,
    ) -> IncidentRecord:
        z = self.get_zone(zone_id)
        iid = incident_id or str(uuid.uuid4())
        now = _utc_now()
        with self._lock, self._connect() as conn:
            if conn.execute("SELECT 1 FROM incidents WHERE id = ?", (iid,)).fetchone():
                return self.get_incident(iid)
            conn.execute(
                """
                INSERT INTO incidents (id, zone_id, status, severity, title, description, lat, lon,
                                       created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (iid, z.id, IncidentStatus.Created.value, severity, title, description, lat, lon,
                 _iso(now), _iso(now)),
            )
            conn.commit()
        return self.get_incident(iid)

    def transition_incident(
        self,
        incident_id: str,
        *,
        target_status: IncidentStatus,
        actor_id: str | None = None,
        responder_id: str | None = None,
        assigned_responder_id: str | None = None,
    ) -> IncidentRecord:
        inc = self.get_incident(incident_id)
        allowed = VALID_INCIDENT_TRANSITIONS.get(inc.status, frozenset())
        if target_status not in allowed:
            raise InvalidStateTransitionError(
                f"Invalid incident transition: {inc.status.value} -> {target_status.value}"
            )
        now = _utc_now()
        eff_resp = responder_id if responder_id is not None else assigned_responder_id
        new_resp = eff_resp if eff_resp is not None else inc.assigned_responder_id
        ack_by = actor_id if target_status == IncidentStatus.Acknowledged else inc.acknowledged_by
        ack_at = now if target_status == IncidentStatus.Acknowledged else inc.acknowledged_at
        assigned_at = now if target_status == IncidentStatus.Assigned else inc.assigned_at
        resolved_at = now if target_status == IncidentStatus.Resolved else inc.resolved_at
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE incidents SET status=?, assigned_responder_id=?, acknowledged_by=?,
                       acknowledged_at=?, assigned_at=?, updated_at=?, resolved_at=?
                WHERE id=?
                """,
                (
                    target_status.value, new_resp, ack_by,
                    _iso(ack_at), _iso(assigned_at), _iso(now), _iso(resolved_at), inc.id,
                ),
            )
            conn.commit()
        return self.get_incident(inc.id)

    def _row_to_responder(self, r: sqlite3.Row) -> ResponderRecord:
        return ResponderRecord(
            id=r["id"],
            username=r["username"],
            full_name=r["full_name"],
            role=Role(r["role"]),
            is_available=bool(r["is_available"]),
            assigned_incident_id=r["assigned_incident_id"],
            gps_consent=bool(r["gps_consent"]),
            lat=r["lat"],
            lon=r["lon"],
            location_updated_at=_parse_dt(r["location_updated_at"]),
            created_at=_parse_dt(r["created_at"]) or _utc_now(),
            updated_at=_parse_dt(r["updated_at"]) or _utc_now(),
        )

    def list_responders(self) -> list[ResponderRecord]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM responders ORDER BY created_at ASC").fetchall()
            return [self._row_to_responder(r) for r in rows]

    def get_responder(self, responder_id: str) -> ResponderRecord:
        with self._lock, self._connect() as conn:
            r = conn.execute("SELECT * FROM responders WHERE id = ? OR username = ?", (responder_id, responder_id)).fetchone()
            if r is None:
                raise EntityNotFoundError(f"Responder not found: {responder_id}")
            return self._row_to_responder(r)

    def create_responder(
        self,
        *,
        username: str,
        full_name: str,
        role: Role | str,
        is_available: bool = False,
        responder_id: str | None = None,
    ) -> ResponderRecord:
        rid = responder_id or str(uuid.uuid4())
        now = _utc_now()
        r_val = role.value if isinstance(role, Role) else Role(role).value
        with self._lock, self._connect() as conn:
            if conn.execute("SELECT 1 FROM responders WHERE username = ?", (username,)).fetchone():
                raise DuplicateEntityError(f"Responder username already exists: {username}")
            conn.execute(
                """
                INSERT INTO responders (id, username, full_name, role, is_available, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (rid, username, full_name, r_val, int(is_available), _iso(now), _iso(now)),
            )
            conn.commit()
        return self.get_responder(rid)

    def update_responder_availability(
        self,
        responder_id: str,
        *,
        is_available: bool,
        assigned_incident_id: str | None = None,
    ) -> ResponderRecord:
        resp = self.get_responder(responder_id)
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE responders SET is_available=?, assigned_incident_id=? WHERE id=?",
                (int(is_available), assigned_incident_id, resp.id),
            )
            conn.commit()
        return self.get_responder(resp.id)

    def update_responder_location(
        self,
        responder_id: str,
        *,
        gps_consent: bool,
        lat: float | None,
        lon: float | None,
        location_updated_at: datetime,
    ) -> ResponderRecord:
        resp = self.get_responder(responder_id)
        if not gps_consent:
            stored_lat, stored_lon, stored_ts = None, None, None
        else:
            stored_lat, stored_lon, stored_ts = lat, lon, _iso(location_updated_at)
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE responders SET gps_consent=?, lat=?, lon=?, location_updated_at=? WHERE id=?",
                (int(gps_consent), stored_lat, stored_lon, stored_ts, resp.id),
            )
            conn.commit()
        return self.get_responder(resp.id)

    def record_telemetry(
        self,
        event: TelemetryCountEvent,
    ) -> tuple[ZoneRecord | None, CapacityAlertEvent | None]:
        now = _utc_now()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO count_history (zone_id, camera_id, ts, person_count, uncertainty_low,
                                           uncertainty_high, density_p_m2, correction_source, is_simulated)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.zone_id, event.camera_id, _iso(event.ts), event.person_count,
                    event.uncertainty_low, event.uncertainty_high, event.density_p_m2,
                    event.correction_source, int(event.is_simulated),
                ),
            )
            row = conn.execute("SELECT * FROM zones WHERE id = ? OR code = ?", (event.zone_id, event.zone_id)).fetchone()
            if row is None:
                conn.commit()
                return None, None
            zone = self._row_to_zone(row)
            prev_level = zone.alert_level
            new_level = _compute_alert_level(event.person_count, zone.capacity, prev_level)
            conn.execute(
                "UPDATE zones SET current_count=?, density_p_m2=?, alert_level=?, updated_at=? WHERE id=?",
                (event.person_count, event.density_p_m2, new_level, _iso(now), zone.id),
            )
            conn.commit()
        updated = self.get_zone(zone.id)
        alert: CapacityAlertEvent | None = None
        if new_level != prev_level and new_level in ("warning", "critical"):
            util = round((event.person_count / float(updated.capacity)) * 100.0, 2) if updated.capacity > 0 else 0.0
            alert = CapacityAlertEvent(
                zone_id=updated.id,
                zone_code=updated.code,
                zone_name=updated.name,
                previous_level=prev_level,
                alert_level=new_level,
                person_count=event.person_count,
                capacity=updated.capacity,
                utilization_pct=util,
                density_p_m2=event.density_p_m2,
                is_simulated=event.is_simulated,
                ts=event.ts,
            )
        return updated, alert

    def list_count_history(
        self,
        *,
        zone_id: str | None = None,
        limit: int = 100,
    ) -> list[TelemetryCountEvent]:
        with self._lock, self._connect() as conn:
            if zone_id is not None:
                rows = conn.execute(
                    "SELECT * FROM count_history WHERE zone_id = ? ORDER BY id DESC LIMIT ?",
                    (zone_id, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM count_history ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        events = [
            TelemetryCountEvent(
                zone_id=r["zone_id"],
                camera_id=r["camera_id"],
                ts=_parse_dt(r["ts"]) or _utc_now(),
                person_count=int(r["person_count"]),
                uncertainty_low=float(r["uncertainty_low"]),
                uncertainty_high=float(r["uncertainty_high"]),
                density_p_m2=float(r["density_p_m2"]),
                correction_source=r["correction_source"],
                is_simulated=bool(r["is_simulated"]),
            )
            for r in rows
        ]
        events.reverse()
        return events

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
        now = _utc_now()
        det = dict(details or {})
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO audit_logs (actor_id, actor_role, action, resource_type, resource_id, details_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (actor_id, actor_role, action, resource_type, resource_id, json.dumps(det), _iso(now)),
            )
            conn.commit()
            row_id = int(cur.lastrowid or 0)
        return AuditLogRecord(
            id=row_id,
            actor_id=actor_id,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=det,
            created_at=now,
        )

    def list_audit_logs(self, limit: int = 100) -> list[AuditLogRecord]:
        with self._lock, self._connect() as conn:
            rows = conn.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        logs = [
            AuditLogRecord(
                id=int(r["id"]),
                actor_id=r["actor_id"],
                actor_role=r["actor_role"],
                action=r["action"],
                resource_type=r["resource_type"],
                resource_id=r["resource_id"],
                details=json.loads(r["details_json"]),
                created_at=_parse_dt(r["created_at"]) or _utc_now(),
            )
            for r in rows
        ]
        logs.reverse()
        return logs
