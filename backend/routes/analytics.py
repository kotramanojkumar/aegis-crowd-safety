"""Analytics summary and append-only audit log query routes."""

from __future__ import annotations

from collections import Counter
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from backend.auth import get_current_user, require_roles
from backend.contracts import IncidentStatus, Role, TelemetryCountEvent, UserClaims
from backend.database import AuditLogRecord, InMemoryAegisRepository, get_repository

router = APIRouter(prefix="/api/v1/analytics", tags=["analytics"])


class ZoneUtilizationItem(BaseModel):
    """Per-zone capacity utilization summary."""

    zone_id: str
    code: str
    name: str
    current_count: int
    capacity: int
    utilization_pct: float
    alert_level: str
    density_p_m2: float
    is_simulated: bool


class AnalyticsSummaryResponse(BaseModel):
    """Dashboard KPIs, zone utilization, count history, and incident counts."""

    kpis: dict[str, Any]
    zones: list[ZoneUtilizationItem]
    count_history: list[TelemetryCountEvent]
    incident_counts: dict[str, int]


class AuditLogListResponse(BaseModel):
    """Append-only audit log listing."""

    logs: list[AuditLogRecord]
    count: int


@router.get("/summary", response_model=AnalyticsSummaryResponse)
def get_analytics_summary(
    history_limit: int = Query(default=50, ge=1, le=500),
    current_user: UserClaims = Depends(get_current_user),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> AnalyticsSummaryResponse:
    """Return dashboard KPIs, zone capacity utilization, count history, and incident counts."""
    _ = current_user
    zones = repo.list_zones()
    cameras = repo.list_cameras()
    incidents = repo.list_incidents()
    responders = repo.list_responders()
    history = repo.list_count_history(limit=history_limit)

    total_people = sum(z.current_count for z in zones)
    total_capacity = sum(z.capacity for z in zones)
    utilization_pct = (
        round((total_people / total_capacity) * 100.0, 2) if total_capacity > 0 else 0.0
    )

    status_counts = Counter(inc.status.value for inc in incidents)
    active_incidents = sum(
        count
        for st, count in status_counts.items()
        if st != IncidentStatus.Resolved.value
    )
    resolved_incidents = status_counts.get(IncidentStatus.Resolved.value, 0)

    healthy_cameras = sum(1 for c in cameras if c.is_active and c.health_status == "healthy")
    available_responders = sum(1 for r in responders if r.is_available)

    zone_items = [
        ZoneUtilizationItem(
            zone_id=z.id,
            code=z.code,
            name=z.name,
            current_count=z.current_count,
            capacity=z.capacity,
            utilization_pct=(
                round((z.current_count / z.capacity) * 100.0, 2) if z.capacity > 0 else 0.0
            ),
            alert_level=z.alert_level,
            density_p_m2=z.density_p_m2,
            is_simulated=z.is_simulated,
        )
        for z in zones
    ]

    return AnalyticsSummaryResponse(
        kpis={
            "total_people": total_people,
            "total_capacity": total_capacity,
            "utilization_pct": utilization_pct,
            "active_incidents": active_incidents,
            "resolved_incidents": resolved_incidents,
            "healthy_cameras": healthy_cameras,
            "total_cameras": len(cameras),
            "available_responders": available_responders,
            "total_responders": len(responders),
        },
        zones=zone_items,
        count_history=history,
        incident_counts={
            status_val.value: status_counts.get(status_val.value, 0)
            for status_val in IncidentStatus
        },
    )


@router.get("/audit-logs", response_model=AuditLogListResponse)
def get_audit_logs(
    limit: int = Query(default=100, ge=1, le=500),
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> AuditLogListResponse:
    """Return append-only audit logs (admin/supervisor only)."""
    _ = current_user
    logs = repo.list_audit_logs(limit=limit)
    return AuditLogListResponse(logs=logs, count=len(logs))
