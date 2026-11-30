"""Full 25-method PostgreSQL + PostGIS repository implementation for Aegis Crowd Safety.

Requires `psycopg[binary]` and a live PostgreSQL 16 + PostGIS 3.4 database.
Never silently falls back to in-memory storage when PostgreSQL is configured.
"""

from __future__ import annotations

import contextlib
import json
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Iterator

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
    _import_psycopg,
    redact_source_uri,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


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


def _polygon_to_wkt(polygon: list[list[float]]) -> str:
    if not polygon or len(polygon) < 3:
        return "POLYGON((0 0, 0 0.0001, 0.0001 0.0001, 0.0001 0, 0 0))"
    pts = [(float(p[1]), float(p[0])) for p in polygon]  # [lat, lon] -> (lon, lat)
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    coords = ", ".join(f"{lon} {lat}" for lon, lat in pts)
    return f"POLYGON(({coords}))"


def _geojson_to_polygon(geojson_str: str | None) -> list[list[float]]:
    if not geojson_str:
        return []
    data = json.loads(geojson_str)
    rings = data.get("coordinates") or []
    if not rings:
        return []
    ring = rings[0]
    pts = [[float(pt[1]), float(pt[0])] for pt in ring]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    return pts


class PostgresPostGISRepository:
    """PostgreSQL + PostGIS repository adapter implementing full AegisRepository CRUD parity."""

    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._psycopg = _import_psycopg()
        self._lock = threading.RLock()
        self._conn: Any = None

    @contextlib.contextmanager
    def _connect(self) -> Iterator[Any]:
        with self._lock:
            try:
                if self._conn is None or self._conn.closed:
                    self._conn = self._psycopg.connect(self._dsn)
            except Exception as exc:
                self._conn = None
                raise RuntimeError(f"Unable to connect to PostgreSQL+PostGIS: {exc}") from exc
            try:
                yield self._conn
            except Exception:
                try:
                    if self._conn is not None and not self._conn.closed:
                        self._conn.rollback()
                except Exception:
                    self._conn = None
                raise

    def clear(self) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "TRUNCATE TABLE counts, responder_availability, notification_state, "
                "incidents, camera_sources, cameras, responders, zones RESTART IDENTITY CASCADE"
            )
            conn.commit()

    def _row_to_zone(self, row: tuple[Any, ...]) -> ZoneRecord:
        return ZoneRecord(
            id=str(row[0]),
            code=str(row[1]),
            name=str(row[2]),
            zone_type=ZoneType(row[3]),
            capacity=int(row[4]),
            area_m2=float(row[5]),
            polygon=_geojson_to_polygon(row[6]),
            current_count=int(row[7]),
            density_p_m2=float(row[8]),
            alert_level=str(row[9]),
            is_simulated=bool(row[10]),
            created_at=row[11],
            updated_at=row[12],
        )

    def list_zones(self) -> list[ZoneRecord]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id::text, code, name, zone_type, capacity, area_m2, ST_AsGeoJSON(geom), "
                "current_count, density_p_m2, alert_level, is_simulated, created_at, updated_at "
                "FROM zones ORDER BY created_at ASC"
            )
            rows = cur.fetchall()
        return [self._row_to_zone(r) for r in rows]

    def get_zone(self, zone_id: str) -> ZoneRecord:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id::text, code, name, zone_type, capacity, area_m2, ST_AsGeoJSON(geom), "
                "current_count, density_p_m2, alert_level, is_simulated, created_at, updated_at "
                "FROM zones WHERE id::text = %s OR code = %s",
                (zone_id, zone_id),
            )
            row = cur.fetchone()
        if row is None:
            raise EntityNotFoundError(f"Zone not found: {zone_id}")
        return self._row_to_zone(row)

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
        zone_id: str | None = None,
    ) -> ZoneRecord:
        zt = zone_type.value if isinstance(zone_type, ZoneType) else ZoneType(zone_type).value
        wkt = _polygon_to_wkt(polygon or [])
        zid = zone_id or str(uuid.uuid4())
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM zones WHERE code = %s", (code,))
            if cur.fetchone():
                raise DuplicateEntityError(f"Zone code already exists: {code}")
            cur.execute(
                "INSERT INTO zones (id, code, name, zone_type, capacity, area_m2, geom, is_simulated) "
                "VALUES (%s::uuid, %s, %s, %s, %s, %s, ST_GeomFromText(%s, 4326), %s)",
                (zid, code, name, zt, capacity, area_m2, wkt, is_simulated),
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
        new_name = name if name is not None else existing.name
        new_zt = (
            zone_type.value if isinstance(zone_type, ZoneType)
            else ZoneType(zone_type).value if zone_type is not None
            else existing.zone_type.value
        )
        new_cap = capacity if capacity is not None else existing.capacity
        new_area = area_m2 if area_m2 is not None else existing.area_m2
        wkt = _polygon_to_wkt(polygon if polygon is not None else existing.polygon)
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE zones SET name=%s, zone_type=%s, capacity=%s, area_m2=%s, "
                "geom=ST_GeomFromText(%s, 4326), updated_at=NOW() WHERE id=%s::uuid",
                (new_name, new_zt, new_cap, new_area, wkt, existing.id),
            )
            conn.commit()
        return self.get_zone(existing.id)

    def seed_ghat_scenario(self) -> dict[str, Any]:
        from backend.database import InMemoryAegisRepository

        mem = InMemoryAegisRepository()
        seeded = mem.seed_ghat_scenario()
        zones_out: list[ZoneRecord] = []
        cams_out: list[CameraRecord] = []
        for z in seeded["zones"]:
            try:
                zones_out.append(self.get_zone(z.code))
            except EntityNotFoundError:
                zones_out.append(
                    self.create_zone(
                        code=z.code, name=z.name, zone_type=z.zone_type,
                        capacity=z.capacity, area_m2=z.area_m2, polygon=z.polygon, is_simulated=z.is_simulated,
                    )
                )
        for c in seeded["cameras"]:
            try:
                cams_out.append(self.get_camera(c.code))
            except EntityNotFoundError:
                z = self.get_zone(mem.get_zone(c.zone_id).code)
                cams_out.append(
                    self.create_camera(
                        zone_id=z.id, code=c.code, name=c.name,
                        source_type=c.source_type, source_uri=c.source_uri,
                        lat=c.lat, lon=c.lon, is_simulated=c.is_simulated,
                    )
                )
        return {
            "scenario": seeded["scenario"],
            "is_simulated": True,
            "zones_seeded": len(zones_out),
            "cameras_seeded": len(cams_out),
            "zones": zones_out,
            "cameras": cams_out,
        }

    def _row_to_camera(self, row: tuple[Any, ...]) -> CameraRecord:
        return CameraRecord(
            id=str(row[0]),
            zone_id=str(row[1]),
            code=str(row[2]),
            name=str(row[3]),
            lat=float(row[4]),
            lon=float(row[5]),
            source_type=SourceType(row[6]),
            source_uri=str(row[7]),
            is_simulated=bool(row[8]),
            is_active=bool(row[9]),
            health_status=str(row[10]),
            last_heartbeat_at=row[11],
            homography_matrix=row[12],
            is_calibrated=bool(row[13]),
            created_at=row[14],
            updated_at=row[15],
        )

    def list_cameras(self) -> list[CameraRecord]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT c.id::text, c.zone_id::text, c.code, c.name, ST_Y(c.location), ST_X(c.location), "
                "COALESCE(cs.source_type, 'SIMULATED'), COALESCE(cs.source_uri, ''), COALESCE(cs.is_simulated, FALSE), "
                "c.is_active, c.health_status, c.last_heartbeat_at, c.homography_json, c.is_calibrated, "
                "c.created_at, c.updated_at "
                "FROM cameras c LEFT JOIN camera_sources cs ON cs.camera_id = c.id ORDER BY c.created_at ASC"
            )
            rows = cur.fetchall()
        return [self._row_to_camera(r) for r in rows]

    def get_camera(self, camera_id: str) -> CameraRecord:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT c.id::text, c.zone_id::text, c.code, c.name, ST_Y(c.location), ST_X(c.location), "
                "COALESCE(cs.source_type, 'SIMULATED'), COALESCE(cs.source_uri, ''), COALESCE(cs.is_simulated, FALSE), "
                "c.is_active, c.health_status, c.last_heartbeat_at, c.homography_json, c.is_calibrated, "
                "c.created_at, c.updated_at "
                "FROM cameras c LEFT JOIN camera_sources cs ON cs.camera_id = c.id "
                "WHERE c.id::text = %s OR c.code = %s",
                (camera_id, camera_id),
            )
            row = cur.fetchone()
        if row is None:
            raise EntityNotFoundError(f"Camera not found: {camera_id}")
        return self._row_to_camera(row)

    def create_camera(
        self,
        *,
        zone_id: str,
        code: str,
        name: str,
        lat: float,
        lon: float,
        source_type: SourceType | str,
        source_uri: str,
        is_simulated: bool = False,
        camera_id: str | None = None,
    ) -> CameraRecord:
        z = self.get_zone(zone_id)
        cid = camera_id or str(uuid.uuid4())
        st = source_type.value if isinstance(source_type, SourceType) else SourceType(source_type).value
        redacted = redact_source_uri(source_uri)
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM cameras WHERE code = %s", (code,))
            if cur.fetchone():
                raise DuplicateEntityError(f"Camera code already exists: {code}")
            cur.execute(
                "INSERT INTO cameras (id, zone_id, code, name, location) "
                "VALUES (%s::uuid, %s::uuid, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
                (cid, z.id, code, name, lon, lat),
            )
            cur.execute(
                "INSERT INTO camera_sources (camera_id, source_type, source_uri, is_simulated) "
                "VALUES (%s::uuid, %s, %s, %s)",
                (cid, st, redacted, is_simulated),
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
        hb = last_heartbeat_at or _utc_now()
        active = is_active if is_active is not None else cam.is_active
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE cameras SET health_status=%s, last_heartbeat_at=%s, is_active=%s, updated_at=NOW() "
                "WHERE id=%s::uuid",
                (health_status, hb, active, cam.id),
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
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE cameras SET homography_json=%s::jsonb, is_calibrated=%s, updated_at=NOW() WHERE id=%s::uuid",
                (json.dumps(homography_matrix), is_calibrated, cam.id),
            )
            conn.commit()
        return self.get_camera(cam.id)

    def delete_camera(self, camera_id: str) -> None:
        cam = self.get_camera(camera_id)
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM cameras WHERE id = %s::uuid", (cam.id,))
            conn.commit()

    def _row_to_incident(self, row: tuple[Any, ...]) -> IncidentRecord:
        return IncidentRecord(
            id=str(row[0]),
            zone_id=str(row[1]),
            status=IncidentStatus(row[2]),
            severity=str(row[3]),
            title=str(row[4]),
            description=row[5],
            lat=row[6],
            lon=row[7],
            assigned_responder_id=str(row[8]) if row[8] else None,
            acknowledged_by=row[9],
            acknowledged_at=row[10],
            assigned_at=row[11],
            resolved_at=row[12],
            created_at=row[13],
            updated_at=row[14],
        )

    def list_incidents(
        self,
        *,
        status: IncidentStatus | None = None,
        zone_id: str | None = None,
    ) -> list[IncidentRecord]:
        with self._connect() as conn, conn.cursor() as cur:
            clauses: list[str] = []
            params: list[Any] = []
            if status is not None:
                clauses.append("status = %s")
                params.append(status.value)
            if zone_id is not None:
                clauses.append("zone_id::text = %s")
                params.append(zone_id)
            where = f"WHERE {' AND '.join(clauses)} " if clauses else ""
            sql = (
                "SELECT id::text, zone_id::text, status, severity, title, description, "
                "ST_Y(location), ST_X(location), assigned_responder_id::text, "
                "acknowledged_by, acknowledged_at, assigned_at, resolved_at, created_at, updated_at "
                f"FROM incidents {where}ORDER BY created_at DESC"
            )
            cur.execute(sql, tuple(params))
            rows = cur.fetchall()
        return [self._row_to_incident(r) for r in rows]

    def get_incident(self, incident_id: str) -> IncidentRecord:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id::text, zone_id::text, status, severity, title, description, "
                "ST_Y(location), ST_X(location), assigned_responder_id::text, "
                "acknowledged_by, acknowledged_at, assigned_at, resolved_at, created_at, updated_at "
                "FROM incidents WHERE id::text = %s",
                (incident_id,),
            )
            row = cur.fetchone()
        if row is None:
            raise EntityNotFoundError(f"Incident not found: {incident_id}")
        return self._row_to_incident(row)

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
        z = self.get_zone(zone_id)
        iid = str(uuid.uuid4())
        with self._connect() as conn, conn.cursor() as cur:
            if lat is not None and lon is not None:
                cur.execute(
                    "INSERT INTO incidents (id, zone_id, status, severity, title, description, location) "
                    "VALUES (%s::uuid, %s::uuid, 'Created', %s, %s, %s, ST_SetSRID(ST_MakePoint(%s, %s), 4326))",
                    (iid, z.id, severity, title, description, lon, lat),
                )
            else:
                cur.execute(
                    "INSERT INTO incidents (id, zone_id, status, severity, title, description) "
                    "VALUES (%s::uuid, %s::uuid, 'Created', %s, %s, %s)",
                    (iid, z.id, severity, title, description),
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
        eff_resp = responder_id if responder_id is not None else assigned_responder_id
        new_resp = eff_resp if eff_resp is not None else inc.assigned_responder_id
        now = _utc_now()
        ack_by = actor_id if target_status == IncidentStatus.Acknowledged else inc.acknowledged_by
        ack_at = now if target_status == IncidentStatus.Acknowledged else inc.acknowledged_at
        assigned_at = now if target_status == IncidentStatus.Assigned else inc.assigned_at
        resolved_at = now if target_status == IncidentStatus.Resolved else inc.resolved_at
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE incidents SET status=%s, assigned_responder_id=%s::uuid, "
                "acknowledged_by=%s, acknowledged_at=%s, assigned_at=%s, resolved_at=%s, updated_at=NOW() "
                "WHERE id=%s::uuid",
                (target_status.value, new_resp, ack_by, ack_at, assigned_at, resolved_at, inc.id),
            )
            conn.commit()
        return self.get_incident(inc.id)

    def _row_to_responder(self, row: tuple[Any, ...]) -> ResponderRecord:
        return ResponderRecord(
            id=str(row[0]),
            username=str(row[1]),
            full_name=str(row[2]),
            role=Role(row[3]),
            gps_consent=bool(row[4]),
            lat=row[5],
            lon=row[6],
            location_updated_at=row[7],
            is_available=bool(row[8]),
            assigned_incident_id=str(row[9]) if row[9] else None,
            created_at=row[10],
            updated_at=row[11],
        )

    def list_responders(self) -> list[ResponderRecord]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT r.id::text, r.username, r.full_name, r.role, r.gps_consent, "
                "ST_Y(r.location), ST_X(r.location), r.location_updated_at, "
                "COALESCE(ra.is_available, FALSE), ra.assigned_incident_id::text, r.created_at, r.updated_at "
                "FROM responders r LEFT JOIN responder_availability ra ON ra.responder_id = r.id "
                "ORDER BY r.created_at ASC"
            )
            rows = cur.fetchall()
        return [self._row_to_responder(r) for r in rows]

    def get_responder(self, responder_id: str) -> ResponderRecord:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT r.id::text, r.username, r.full_name, r.role, r.gps_consent, "
                "ST_Y(r.location), ST_X(r.location), r.location_updated_at, "
                "COALESCE(ra.is_available, FALSE), ra.assigned_incident_id::text, r.created_at, r.updated_at "
                "FROM responders r LEFT JOIN responder_availability ra ON ra.responder_id = r.id "
                "WHERE r.id::text = %s OR r.username = %s",
                (responder_id, responder_id),
            )
            row = cur.fetchone()
        if row is None:
            raise EntityNotFoundError(f"Responder not found: {responder_id}")
        return self._row_to_responder(row)

    def create_responder(
        self,
        *,
        username: str,
        full_name: str,
        role: Role | str,
        gps_consent: bool = False,
        lat: float | None = None,
        lon: float | None = None,
        is_available: bool = False,
        responder_id: str | None = None,
    ) -> ResponderRecord:
        rid = responder_id or str(uuid.uuid4())
        r_val = role.value if isinstance(role, Role) else Role(role).value
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1 FROM responders WHERE username = %s", (username,))
            if cur.fetchone():
                raise DuplicateEntityError(f"Responder username already exists: {username}")
            if gps_consent and lat is not None and lon is not None:
                cur.execute(
                    "INSERT INTO responders (id, username, full_name, role, password_hash, gps_consent, location, location_updated_at) "
                    "VALUES (%s::uuid, %s, %s, %s, %s, TRUE, ST_SetSRID(ST_MakePoint(%s, %s), 4326), NOW())",
                    (rid, username, full_name, r_val, "external-managed", lon, lat),
                )
            else:
                cur.execute(
                    "INSERT INTO responders (id, username, full_name, role, password_hash, gps_consent) "
                    "VALUES (%s::uuid, %s, %s, %s, %s, FALSE)",
                    (rid, username, full_name, r_val, "external-managed"),
                )
            cur.execute(
                "INSERT INTO responder_availability (responder_id, is_available) VALUES (%s::uuid, %s)",
                (rid, is_available),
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
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO responder_availability (responder_id, is_available, assigned_incident_id) "
                "VALUES (%s::uuid, %s, %s::uuid) "
                "ON CONFLICT (responder_id) DO UPDATE SET is_available=EXCLUDED.is_available, "
                "assigned_incident_id=EXCLUDED.assigned_incident_id, updated_at=NOW()",
                (resp.id, is_available, assigned_incident_id),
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
        with self._connect() as conn, conn.cursor() as cur:
            if not gps_consent or lat is None or lon is None:
                cur.execute(
                    "UPDATE responders SET gps_consent=FALSE, location=NULL, location_updated_at=NULL, updated_at=NOW() "
                    "WHERE id=%s::uuid",
                    (resp.id,),
                )
            else:
                cur.execute(
                    "UPDATE responders SET gps_consent=TRUE, "
                    "location=ST_SetSRID(ST_MakePoint(%s, %s), 4326), location_updated_at=%s, updated_at=NOW() "
                    "WHERE id=%s::uuid",
                    (lon, lat, location_updated_at, resp.id),
                )
            conn.commit()
        return self.get_responder(resp.id)

    def record_telemetry(
        self,
        event: TelemetryCountEvent,
    ) -> tuple[ZoneRecord | None, CapacityAlertEvent | None]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO counts (zone_id, camera_id, ts, person_count, uncertainty_low, uncertainty_high, "
                "density_p_m2, correction_source, is_simulated) "
                "VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, %s, %s, %s)",
                (
                    event.zone_id, event.camera_id, event.ts, event.person_count,
                    event.uncertainty_low, event.uncertainty_high, event.density_p_m2,
                    event.correction_source, event.is_simulated,
                ),
            )
            cur.execute(
                "SELECT id::text, capacity, alert_level FROM zones WHERE id::text = %s OR code = %s",
                (event.zone_id, event.zone_id),
            )
            zrow = cur.fetchone()
            if zrow is None:
                conn.commit()
                return None, None
            zid, capacity, prev_level = str(zrow[0]), int(zrow[1]), str(zrow[2])
            # Multi-camera deduplication per zone/ghat:
            # Query recent active cameras for this zone within a 15-second window,
            # taking the max non-overlapping count rather than blind addition or replacement.
            cur.execute(
                "SELECT DISTINCT ON (camera_id) camera_id, person_count "
                "FROM counts WHERE zone_id = %s::uuid AND ts >= (NOW() - INTERVAL '15 seconds') "
                "ORDER BY camera_id, ts DESC",
                (zid,),
            )
            active_cams = cur.fetchall()
            if active_cams and len(active_cams) > 1:
                # Deduplicate: max observed count across overlapping angles on the same ghat/zone
                eff_count = max(int(r[1]) for r in active_cams)
            else:
                eff_count = event.person_count

            new_level = _compute_alert_level(eff_count, capacity, prev_level)
            cur.execute(
                "UPDATE zones SET current_count=%s, density_p_m2=%s, alert_level=%s, updated_at=NOW() WHERE id=%s::uuid",
                (eff_count, event.density_p_m2, new_level, zid),
            )
            conn.commit()

        updated = self.get_zone(zid)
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
        with self._connect() as conn, conn.cursor() as cur:
            if zone_id is not None:
                cur.execute(
                    "SELECT zone_id::text, camera_id::text, ts, person_count, uncertainty_low, uncertainty_high, "
                    "density_p_m2, correction_source, is_simulated FROM counts WHERE zone_id::text = %s "
                    "ORDER BY id DESC LIMIT %s",
                    (zone_id, limit),
                )
            else:
                cur.execute(
                    "SELECT zone_id::text, camera_id::text, ts, person_count, uncertainty_low, uncertainty_high, "
                    "density_p_m2, correction_source, is_simulated FROM counts ORDER BY id DESC LIMIT %s",
                    (limit,),
                )
            rows = cur.fetchall()
        events = [
            TelemetryCountEvent(
                zone_id=r[0],
                camera_id=r[1],
                ts=r[2],
                person_count=int(r[3]),
                uncertainty_low=float(r[4]),
                uncertainty_high=float(r[5]),
                density_p_m2=float(r[6]),
                correction_source=r[7],
                is_simulated=bool(r[8]),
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
        det = dict(details or {})
        actor_uuid: str | None = None
        if actor_id:
            try:
                actor_uuid = str(uuid.UUID(actor_id))
            except ValueError:
                det.setdefault("actor_id_raw", actor_id)
                actor_uuid = None

        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO audit_logs (actor_id, actor_role, action, resource_type, resource_id, details) "
                "VALUES (%s::uuid, %s, %s, %s, %s, %s::jsonb) RETURNING id, created_at",
                (actor_uuid, actor_role, action, resource_type, resource_id, json.dumps(det)),
            )
            row = cur.fetchone()
            conn.commit()
        return AuditLogRecord(
            id=int(row[0]),
            actor_id=actor_uuid,
            actor_role=actor_role,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            details=det,
            created_at=row[1],
        )

    def list_audit_logs(self, limit: int = 100) -> list[AuditLogRecord]:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id, actor_id::text, actor_role, action, resource_type, resource_id, details, created_at "
                "FROM audit_logs ORDER BY id DESC LIMIT %s",
                (limit,),
            )
            rows = cur.fetchall()
        logs = [
            AuditLogRecord(
                id=int(r[0]),
                actor_id=str(r[1]) if r[1] is not None else None,
                actor_role=r[2],
                action=r[3],
                resource_type=r[4],
                resource_id=r[5],
                details=dict(r[6] or {}),
                created_at=r[7],
            )
            for r in rows
        ]
        logs.reverse()
        return logs

    def get_user_credentials(self, username: str) -> tuple[str, str, Role, str] | None:
        """Fetch (user_id, username, role, password_hash) from responders table."""
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id::text, username, role, password_hash FROM responders WHERE username = %s",
                (username,),
            )
            row = cur.fetchone()
        if row is None:
            return None
        return (str(row[0]), str(row[1]), Role(row[2]), str(row[3]))

    def upsert_user_credentials(
        self,
        *,
        user_id: str | None = None,
        username: str,
        full_name: str,
        role: Role,
        password_hash: str,
    ) -> str:
        """Create or update a user credential record in responders table."""
        uid = user_id or str(uuid.uuid4())
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO responders (id, username, full_name, role, password_hash) "
                "VALUES (%s::uuid, %s, %s, %s, %s) "
                "ON CONFLICT (username) DO UPDATE SET role=EXCLUDED.role, password_hash=EXCLUDED.password_hash, updated_at=NOW() "
                "RETURNING id::text",
                (uid, username, full_name, role.value, password_hash),
            )
            row = cur.fetchone()
            conn.commit()
        return str(row[0])
