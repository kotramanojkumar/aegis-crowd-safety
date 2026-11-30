"""Incident spatial/temporal deduplication and unacknowledged escalation engine."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.contracts import IncidentStatus
from backend.database import IncidentRecord, InMemoryAegisRepository

EARTH_RADIUS_M = 6_371_000.0

EscalationLevel = Literal["next_candidate", "supervisor", "control_room"]

_ESCALATION_TARGETS: dict[EscalationLevel, str] = {
    "next_candidate": "responder",
    "supervisor": "supervisor",
    "control_room": "admin",
}


def haversine_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle Haversine distance in meters between two WGS84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * (math.sin(d_lambda / 2.0) ** 2)
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_M * c


def _utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


class DedupResult(BaseModel):
    """Outcome of checking/merging a candidate incident against existing incidents."""

    model_config = ConfigDict(extra="forbid")

    is_duplicate: bool
    primary_incident_id: str
    merged_incident_id: str | None = None
    reason: str
    distance_m: float | None = None
    time_delta_seconds: float | None = None
    merged_count: int = 1
    audit_trail: list[dict[str, Any]] = Field(default_factory=list)


class IncidentDeduplicator:
    """Merges duplicate incidents matching zone/title, spatial radius, and time window."""

    def __init__(
        self,
        *,
        max_distance_m: float = 50.0,
        window_seconds: float = 300.0,
    ) -> None:
        if max_distance_m < 0.0:
            raise ValueError("max_distance_m must be >= 0.")
        if window_seconds < 0.0:
            raise ValueError("window_seconds must be >= 0.")
        self.max_distance_m = max_distance_m
        self.window_seconds = window_seconds
        self._merge_history: dict[str, list[dict[str, Any]]] = {}

    def get_merge_history(self, primary_incident_id: str) -> list[dict[str, Any]]:
        """Return preserved audit history of merged duplicates for a primary incident."""
        return [dict(item) for item in self._merge_history.get(primary_incident_id, [])]

    def find_duplicate(
        self,
        candidate: IncidentRecord,
        existing: Sequence[IncidentRecord],
    ) -> tuple[IncidentRecord, float, float] | None:
        """Find the best matching non-resolved existing incident within space/time bounds."""
        best_match: tuple[IncidentRecord, float, float] | None = None
        cand_ts = _utc(candidate.created_at)
        cand_title = candidate.title.strip().lower()

        for inc in existing:
            if inc.id == candidate.id or inc.status == IncidentStatus.Resolved:
                continue

            same_zone = inc.zone_id == candidate.zone_id
            same_title = inc.title.strip().lower() == cand_title
            if not (same_zone or same_title):
                continue

            dt_sec = abs((cand_ts - _utc(inc.created_at)).total_seconds())
            if dt_sec > self.window_seconds:
                continue

            if (
                candidate.lat is not None
                and candidate.lon is not None
                and inc.lat is not None
                and inc.lon is not None
            ):
                dist_m = haversine_distance_m(inc.lat, inc.lon, candidate.lat, candidate.lon)
                if dist_m > self.max_distance_m:
                    continue
            elif same_zone:
                dist_m = 0.0
            else:
                continue

            if best_match is None or (dist_m, dt_sec) < (best_match[1], best_match[2]):
                best_match = (inc, dist_m, dt_sec)

        return best_match

    def deduplicate(
        self,
        candidate: IncidentRecord,
        existing: Sequence[IncidentRecord],
        *,
        repo: InMemoryAegisRepository | None = None,
        actor_id: str | None = None,
        actor_role: str | None = None,
    ) -> DedupResult:
        """Merge candidate into a matching primary incident while preserving audit history."""
        match = self.find_duplicate(candidate, existing)
        if match is None:
            return DedupResult(
                is_duplicate=False,
                primary_incident_id=candidate.id,
                reason="no_duplicate_found",
            )

        primary, dist_m, dt_sec = match
        entry = {
            "merged_incident_id": candidate.id,
            "merged_zone_id": candidate.zone_id,
            "merged_title": candidate.title,
            "merged_severity": candidate.severity,
            "distance_m": round(dist_m, 3),
            "time_delta_seconds": round(dt_sec, 3),
            "merged_at": datetime.now(timezone.utc).isoformat(),
        }
        history = self._merge_history.setdefault(primary.id, [])
        history.append(entry)

        if repo is not None:
            repo.append_audit_log(
                actor_id=actor_id,
                actor_role=actor_role,
                action="incident.deduplicated",
                resource_type="incident",
                resource_id=primary.id,
                details=entry,
            )

        return DedupResult(
            is_duplicate=True,
            primary_incident_id=primary.id,
            merged_incident_id=candidate.id,
            reason="merged_into_existing_incident",
            distance_m=round(dist_m, 3),
            time_delta_seconds=round(dt_sec, 3),
            merged_count=1 + len(history),
            audit_trail=[dict(item) for item in history],
        )


class EscalationAction(BaseModel):
    """Structured escalation action emitted for an unacknowledged Notified incident."""

    model_config = ConfigDict(extra="forbid")

    incident_id: str
    zone_id: str
    level: EscalationLevel
    elapsed_seconds: float = Field(ge=0.0)
    reason: str
    target_role: str
    escalated_at: datetime


class EscalationEngine:
    """Escalates unacknowledged Notified incidents: next_candidate -> supervisor -> control_room."""

    def __init__(
        self,
        *,
        next_candidate_after_sec: float = 60.0,
        supervisor_after_sec: float = 180.0,
        control_room_after_sec: float = 300.0,
    ) -> None:
        if not (0.0 <= next_candidate_after_sec <= supervisor_after_sec <= control_room_after_sec):
            raise ValueError(
                "Escalation thresholds must satisfy 0 <= next_candidate <= supervisor <= control_room."
            )
        self.next_candidate_after_sec = next_candidate_after_sec
        self.supervisor_after_sec = supervisor_after_sec
        self.control_room_after_sec = control_room_after_sec
        self._emitted_levels: dict[str, set[EscalationLevel]] = {}

    def _determine_level(self, elapsed_sec: float) -> EscalationLevel | None:
        if elapsed_sec >= self.control_room_after_sec:
            return "control_room"
        if elapsed_sec >= self.supervisor_after_sec:
            return "supervisor"
        if elapsed_sec >= self.next_candidate_after_sec:
            return "next_candidate"
        return None

    def evaluate_incident(
        self,
        incident: IncidentRecord,
        *,
        now: datetime | None = None,
        notified_at: datetime | None = None,
    ) -> EscalationAction | None:
        """Evaluate a single incident and emit an EscalationAction if a new tier is reached."""
        if incident.status != IncidentStatus.Notified or incident.acknowledged_at is not None:
            return None

        ref_now = _utc(now or datetime.now(timezone.utc))
        ref_start = _utc(notified_at or incident.updated_at or incident.created_at)
        elapsed_sec = max(0.0, (ref_now - ref_start).total_seconds())

        level = self._determine_level(elapsed_sec)
        if level is None:
            return None

        emitted = self._emitted_levels.setdefault(incident.id, set())
        if level in emitted:
            return None

        emitted.add(level)
        return EscalationAction(
            incident_id=incident.id,
            zone_id=incident.zone_id,
            level=level,
            elapsed_seconds=round(elapsed_sec, 3),
            reason=f"Unacknowledged Notified incident exceeded {elapsed_sec:.1f}s -> {level}",
            target_role=_ESCALATION_TARGETS[level],
            escalated_at=ref_now,
        )

    def evaluate_batch(
        self,
        incidents: Sequence[IncidentRecord],
        *,
        now: datetime | None = None,
        notified_at_map: dict[str, datetime] | None = None,
    ) -> list[EscalationAction]:
        """Evaluate a batch of incidents and return any triggered EscalationAction records."""
        actions: list[EscalationAction] = []
        for inc in incidents:
            notified_at = notified_at_map.get(inc.id) if notified_at_map else None
            action = self.evaluate_incident(inc, now=now, notified_at=notified_at)
            if action is not None:
                actions.append(action)
        return actions
