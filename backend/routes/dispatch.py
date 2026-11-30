"""Dispatch candidate ranking, notification, escalation, and drill seeding routes."""

from __future__ import annotations

import threading
import uuid
from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Body, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import require_roles
from backend.contracts import IncidentStatus, Role, UserClaims, ZoneType
from backend.database import (
    EntityNotFoundError,
    IncidentRecord,
    InMemoryAegisRepository,
    InvalidStateTransitionError,
    ResponderRecord,
    ZoneRecord,
    get_repository,
)
from backend.dispatch.osrm_router import (
    CongestionAwareDispatcher,
    DispatchPlan,
    DispatchStrategy,
    OSRMClient,
)
from backend.incidents.dedup_and_escalation import EscalationAction, EscalationEngine
from backend.notifications.dispatcher import (
    NotificationDispatcher,
    NotificationResult,
    NotificationState,
    NotificationTarget,
)
from backend.ws import DashboardWebSocketManager, get_ws_manager

router = APIRouter(prefix="/api/v1/dispatch", tags=["dispatch"])

_STATE_LOCK = threading.Lock()
_NOTIFICATION_STATES: dict[str, list[NotificationState]] = {}
_ESCALATION_ENGINE = EscalationEngine()


class CandidatesRequest(BaseModel):
    """Optional parameters for ranking dispatch candidates."""

    model_config = ConfigDict(extra="forbid")

    strategy: DispatchStrategy = "congestion_aware"
    required_role: Role | None = None
    zone_density_p_m2: float | None = Field(default=None, ge=0.0)
    osrm_base_url: str | None = None


class NotifyRequest(BaseModel):
    """Optional parameters for notifying responders of an incident."""

    model_config = ConfigDict(extra="forbid")

    responder_ids: list[str] | None = None
    targets: list[NotificationTarget] | None = None
    strategy: DispatchStrategy = "congestion_aware"
    top_k: int = Field(default=3, ge=1, le=20)


class NotifyResponse(BaseModel):
    """Response from incident notification dispatch."""

    model_config = ConfigDict(extra="forbid")

    incident: IncidentRecord
    notification_state: NotificationState


class EscalateRequest(BaseModel):
    """Optional parameters for evaluating incident escalation."""

    model_config = ConfigDict(extra="forbid")

    simulated_elapsed_seconds: float | None = Field(default=None, ge=0.0)


class EscalateResponse(BaseModel):
    """Response from running the escalation engine on an incident."""

    model_config = ConfigDict(extra="forbid")

    incident_id: str
    escalated: bool
    action: EscalationAction | None = None


class SimScenarioResponse(BaseModel):
    """Seeded clearly labelled simulated Gate 5 emergency drill."""

    model_config = ConfigDict(extra="forbid")

    is_simulated: Literal[True] = True
    zone: ZoneRecord
    incident: IncidentRecord
    responders: list[ResponderRecord]


def get_notification_dispatcher() -> NotificationDispatcher:
    """Dependency returning NotificationDispatcher."""
    return NotificationDispatcher()


def get_escalation_engine() -> EscalationEngine:
    """Dependency returning process-wide EscalationEngine."""
    return _ESCALATION_ENGINE


def _record_notification_state(state: NotificationState) -> None:
    with _STATE_LOCK:
        _NOTIFICATION_STATES.setdefault(state.incident_id, []).append(state)


def _latest_notified_at(incident_id: str) -> datetime | None:
    with _STATE_LOCK:
        states = _NOTIFICATION_STATES.get(incident_id)
        if not states:
            return None
        return states[-1].notified_at


@router.post("/incidents/{incident_id}/candidates", response_model=DispatchPlan)
def rank_incident_candidates(
    incident_id: str,
    payload: CandidatesRequest = Body(default_factory=CandidatesRequest),
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> DispatchPlan:
    """Return ranked eligible responders and rejected responders with reasons."""
    _ = current_user
    incident = repo.get_incident(incident_id)
    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found.",
        )

    zone = repo.get_zone(incident.zone_id)
    density = (
        payload.zone_density_p_m2
        if payload.zone_density_p_m2 is not None
        else (zone.density_p_m2 if zone is not None else 0.0)
    )
    osrm_client = OSRMClient(base_url=payload.osrm_base_url)
    dispatcher = CongestionAwareDispatcher(osrm_client=osrm_client)
    return dispatcher.rank_candidates(
        incident=incident,
        responders=repo.list_responders(),
        zone_density_p_m2=density,
        strategy=payload.strategy,
        required_role=payload.required_role,
    )


@router.post("/incidents/{incident_id}/notify", response_model=NotifyResponse)
async def notify_incident_candidates(
    incident_id: str,
    payload: NotifyRequest = Body(default_factory=NotifyRequest),
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
    ws_manager: DashboardWebSocketManager = Depends(get_ws_manager),
    notifier: NotificationDispatcher = Depends(get_notification_dispatcher),
) -> NotifyResponse:
    """Transition Created -> Notified, dispatch notifications, log audit, and broadcast WS."""
    incident = repo.get_incident(incident_id)
    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found.",
        )

    try:
        updated = repo.transition_incident(
            incident_id,
            target_status=IncidentStatus.Notified,
            actor_id=current_user.sub,
        )
    except InvalidStateTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    target_map: dict[str, NotificationTarget] = {
        t.responder_id: t for t in (payload.targets or [])
    }
    if payload.responder_ids is not None:
        selected_ids = list(payload.responder_ids)
    else:
        zone = repo.get_zone(updated.zone_id)
        plan = CongestionAwareDispatcher().rank_candidates(
            incident=updated,
            responders=repo.list_responders(),
            zone_density_p_m2=zone.density_p_m2 if zone is not None else 0.0,
            strategy=payload.strategy,
        )
        selected_ids = [c.responder_id for c in plan.candidates[: payload.top_k]]

    results: list[NotificationResult] = []
    for rid in selected_ids:
        target = target_map.get(rid, NotificationTarget(responder_id=rid))
        results.extend(
            notifier.notify_responder(
                target=target,
                incident_id=updated.id,
                title=updated.title,
                severity=updated.severity,
                zone_id=updated.zone_id,
            )
        )

    now = datetime.now(timezone.utc)
    state = NotificationState(
        incident_id=updated.id,
        notified_at=now,
        target_responder_ids=selected_ids,
        results=results,
    )
    _record_notification_state(state)

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="incident.notified",
        resource_type="incident",
        resource_id=updated.id,
        details={
            "target_responder_ids": selected_ids,
            "delivery_statuses": [r.delivery_status for r in results],
        },
    )
    await ws_manager.emit(
        "incident.state_changed",
        {
            "incident_id": updated.id,
            "zone_id": updated.zone_id,
            "status": updated.status.value,
            "severity": updated.severity,
            "title": updated.title,
            "notified_responders": selected_ids,
        },
    )
    return NotifyResponse(incident=updated, notification_state=state)


@router.post("/incidents/{incident_id}/escalate", response_model=EscalateResponse)
def escalate_incident(
    incident_id: str,
    payload: EscalateRequest = Body(default_factory=EscalateRequest),
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
    engine: EscalationEngine = Depends(get_escalation_engine),
) -> EscalateResponse:
    """Evaluate EscalationEngine for an unacknowledged Notified incident and log audit."""
    incident = repo.get_incident(incident_id)
    if incident is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Incident '{incident_id}' not found.",
        )

    notified_at = _latest_notified_at(incident_id) or incident.updated_at
    eval_now = (
        notified_at + timedelta(seconds=payload.simulated_elapsed_seconds)
        if payload.simulated_elapsed_seconds is not None
        else datetime.now(timezone.utc)
    )
    action = engine.evaluate_incident(
        incident,
        now=eval_now,
        notified_at=notified_at,
    )
    if action is not None:
        repo.append_audit_log(
            actor_id=current_user.sub,
            actor_role=current_user.role.value,
            action="incident.escalated",
            resource_type="incident",
            resource_id=incident.id,
            details=action.model_dump(mode="json"),
        )
    return EscalateResponse(
        incident_id=incident.id,
        escalated=action is not None,
        action=action,
    )


@router.post("/sim-scenario", status_code=status.HTTP_201_CREATED, response_model=SimScenarioResponse)
def seed_simulated_dispatch_scenario(
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> SimScenarioResponse:
    """Seed a clearly labelled is_simulated=True emergency drill with 3 consented responders."""
    suffix = uuid.uuid4().hex[:6]
    zone = repo.create_zone(
        code=f"SIM-GATE5-{suffix}",
        name=f"[SIMULATED] Gate 5 Drill Zone {suffix}",
        zone_type=ZoneType.danger,
        capacity=100,
        area_m2=50.0,
        polygon=[[77.5940, 12.9710], [77.5948, 12.9710], [77.5948, 12.9718], [77.5940, 12.9718]],
        is_simulated=True,
    )

    incident = repo.create_incident(
        zone_id=zone.id,
        severity="critical",
        title=f"[SIMULATED] Gate 5 Medical Bottleneck Drill ({suffix})",
        description="Simulated emergency drill for Gate 5 dispatch verification (is_simulated=True).",
        lat=12.9714,
        lon=77.5944,
    )

    now = datetime.now(timezone.utc)
    # 1) Very close medical responder, but stale GPS (> 120s)
    r_stale = repo.create_responder(
        username=f"sim_near_stale_{suffix}",
        full_name="[SIMULATED] Near Stale Medical",
        role=Role.medical,
        gps_consent=True,
        lat=12.9715,
        lon=77.5945,
        is_available=True,
    )
    r_stale = repo.update_responder_location(
        r_stale.id,
        gps_consent=True,
        lat=12.9715,
        lon=77.5945,
        location_updated_at=now - timedelta(seconds=600),
    )

    # 2) Mid-distance security responder, fresh GPS
    r_mid = repo.create_responder(
        username=f"sim_mid_security_{suffix}",
        full_name="[SIMULATED] Mid Fresh Security",
        role=Role.security,
        gps_consent=True,
        lat=12.9722,
        lon=77.5952,
        is_available=True,
    )
    r_mid = repo.update_responder_location(
        r_mid.id,
        gps_consent=True,
        lat=12.9722,
        lon=77.5952,
        location_updated_at=now - timedelta(seconds=10),
    )

    # 3) Slightly farther medical responder, fresh GPS
    r_med = repo.create_responder(
        username=f"sim_far_medical_{suffix}",
        full_name="[SIMULATED] Far Fresh Medical",
        role=Role.medical,
        gps_consent=True,
        lat=12.9730,
        lon=77.5960,
        is_available=True,
    )
    r_med = repo.update_responder_location(
        r_med.id,
        gps_consent=True,
        lat=12.9730,
        lon=77.5960,
        location_updated_at=now - timedelta(seconds=5),
    )

    responders = [r_stale, r_mid, r_med]
    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="dispatch.sim_scenario_seeded",
        resource_type="incident",
        resource_id=incident.id,
        details={
            "is_simulated": True,
            "zone_id": zone.id,
            "responder_ids": [r.id for r in responders],
        },
    )
    return SimScenarioResponse(
        is_simulated=True,
        zone=zone,
        incident=incident,
        responders=responders,
    )
