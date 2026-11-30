"""OSRM table routing client, Haversine fallback, and congestion-aware responder scoring."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Sequence
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.config import get_settings
from backend.contracts import Role
from backend.database import IncidentRecord, ResponderRecord
from backend.incidents.dedup_and_escalation import haversine_distance_m

RouteSource = Literal["osrm_live", "haversine_fallback"]
DispatchStrategy = Literal["congestion_aware", "nearest_by_distance"]


class RouteEstimate(BaseModel):
    """Walking route ETA and distance estimate for a single responder."""

    model_config = ConfigDict(extra="forbid")

    responder_id: str
    eta_base_sec: float = Field(ge=0.0)
    distance_m: float = Field(ge=0.0)
    route_source: RouteSource


class RejectedResponder(BaseModel):
    """Responder excluded from dispatch with explicit rejection reason."""

    model_config = ConfigDict(extra="forbid")

    responder_id: str
    username: str
    reason: str


class RankedCandidate(BaseModel):
    """Eligible responder ranked for incident dispatch."""

    model_config = ConfigDict(extra="forbid")

    responder_id: str
    username: str
    full_name: str
    role: Role
    eta_base_sec: float = Field(ge=0.0)
    eta_adjusted_sec: float = Field(ge=0.0)
    distance_m: float = Field(ge=0.0)
    route_source: RouteSource
    score: float = Field(ge=0.0)
    eta_norm: float = Field(ge=0.0, le=1.0)
    skill_mismatch: float = Field(ge=0.0, le=1.0)
    workload_norm: float = Field(ge=0.0, le=1.0)
    staleness_norm: float = Field(ge=0.0, le=1.0)
    rank: int = Field(ge=1)


class DispatchPlan(BaseModel):
    """Complete dispatch evaluation including ranked candidates and rejected responders."""

    model_config = ConfigDict(extra="forbid")

    incident_id: str
    strategy: DispatchStrategy
    zone_density_p_m2: float = Field(ge=0.0)
    route_source: Literal["osrm_live", "haversine_fallback", "none"]
    candidates: list[RankedCandidate]
    rejected: list[RejectedResponder]


class OSRMClient:
    """Stdlib HTTP client for OSRM foot table API with clean None fallback on failure."""

    def __init__(
        self,
        *,
        base_url: str | None = None,
        timeout_sec: float = 1.5,
    ) -> None:
        resolved = base_url if base_url is not None else os.getenv("AEGIS_OSRM_URL", "")
        self.base_url = resolved.rstrip("/")
        self.timeout_sec = timeout_sec

    def estimate_routes(
        self,
        *,
        incident_lat: float,
        incident_lon: float,
        responders: Sequence[ResponderRecord],
    ) -> dict[str, RouteEstimate] | None:
        """Query OSRM /table/v1/foot; return None when unconfigured or unreachable."""
        if not self.base_url or not responders:
            return None

        coords_parts = [f"{incident_lon},{incident_lat}"]
        valid_responders: list[ResponderRecord] = []
        for r in responders:
            if r.lat is None or r.lon is None:
                continue
            coords_parts.append(f"{r.lon},{r.lat}")
            valid_responders.append(r)

        if not valid_responders:
            return None

        coords = ";".join(coords_parts)
        sources = ";".join(str(i) for i in range(1, len(valid_responders) + 1))
        url = (
            f"{self.base_url}/table/v1/foot/{coords}"
            f"?sources={sources}&destinations=0&annotations=duration,distance"
        )

        req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                if getattr(resp, "status", 200) != 200:
                    return None
                payload = json.loads(resp.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, json.JSONDecodeError):
            return None

        if not isinstance(payload, dict) or payload.get("code") != "Ok":
            return None

        durations = payload.get("durations")
        distances = payload.get("distances")
        if (
            not isinstance(durations, list)
            or not isinstance(distances, list)
            or len(durations) != len(valid_responders)
            or len(distances) != len(valid_responders)
        ):
            return None

        estimates: dict[str, RouteEstimate] = {}
        for idx, resp_rec in enumerate(valid_responders):
            dur_row = durations[idx]
            dist_row = distances[idx]
            if not isinstance(dur_row, list) or not isinstance(dist_row, list):
                return None
            dur = dur_row[0] if dur_row else None
            dist = dist_row[0] if dist_row else None
            if dur is None or dist is None:
                return None
            estimates[resp_rec.id] = RouteEstimate(
                responder_id=resp_rec.id,
                eta_base_sec=max(0.0, float(dur)),
                distance_m=max(0.0, float(dist)),
                route_source="osrm_live",
            )
        return estimates


class HaversineFallbackEstimator:
    """Straight-line Haversine distance and walking-speed ETA fallback estimator."""

    def __init__(self, *, walking_speed_mps: float = 1.4) -> None:
        if walking_speed_mps <= 0.0:
            raise ValueError("walking_speed_mps must be > 0.")
        self.walking_speed_mps = walking_speed_mps

    def estimate_routes(
        self,
        *,
        incident_lat: float,
        incident_lon: float,
        responders: Sequence[ResponderRecord],
    ) -> dict[str, RouteEstimate]:
        """Compute Haversine fallback estimates with route_source='haversine_fallback'."""
        estimates: dict[str, RouteEstimate] = {}
        for r in responders:
            if r.lat is None or r.lon is None:
                continue
            dist_m = haversine_distance_m(r.lat, r.lon, incident_lat, incident_lon)
            estimates[r.id] = RouteEstimate(
                responder_id=r.id,
                eta_base_sec=dist_m / self.walking_speed_mps,
                distance_m=dist_m,
                route_source="haversine_fallback",
            )
        return estimates


def _infer_preferred_role(
    *,
    required_role: Role | None,
    incident_title: str,
) -> Role | None:
    if required_role is not None:
        return required_role
    lowered = incident_title.lower()
    if any(k in lowered for k in ("medical", "injury", "injured", "faint", "cardiac")):
        return Role.medical
    if any(k in lowered for k in ("crowd", "crush", "bottleneck", "security", "fight", "breach")):
        return Role.security
    return None


def _compute_skill_mismatch(
    *,
    responder_role: Role,
    preferred_role: Role | None,
) -> float:
    if preferred_role is None:
        return 0.0
    if responder_role == preferred_role:
        return 0.0
    if responder_role in (Role.supervisor, Role.admin):
        return 0.3
    if responder_role == Role.volunteer:
        return 0.6
    return 1.0


class CongestionAwareDispatcher:
    """Ranks eligible consented responders using congestion-adjusted ETA and multi-factor score."""

    def __init__(
        self,
        *,
        osrm_client: OSRMClient | None = None,
        fallback_estimator: HaversineFallbackEstimator | None = None,
        alpha: float = 0.8,
        rho_free: float = 1.0,
        beta: float = 1.5,
        w1_eta: float = 0.45,
        w2_skill: float = 0.25,
        w3_workload: float = 0.15,
        w4_staleness: float = 0.15,
    ) -> None:
        self.osrm_client = osrm_client or OSRMClient()
        self.fallback_estimator = fallback_estimator or HaversineFallbackEstimator()
        self.alpha = alpha
        self.rho_free = rho_free
        self.beta = beta
        self.w1_eta = w1_eta
        self.w2_skill = w2_skill
        self.w3_workload = w3_workload
        self.w4_staleness = w4_staleness

    def adjust_eta_for_congestion(self, eta_base_sec: float, zone_density_p_m2: float) -> float:
        """Inflate base ETA when crowd density exceeds free-flow threshold rho_free."""
        excess = max(0.0, zone_density_p_m2 - self.rho_free)
        multiplier = 1.0 + self.alpha * (excess ** self.beta)
        return eta_base_sec * multiplier

    def filter_eligible(
        self,
        responders: Sequence[ResponderRecord],
        *,
        now: datetime | None = None,
        stale_threshold_sec: int | None = None,
    ) -> tuple[list[ResponderRecord], list[RejectedResponder]]:
        """Strictly reject unavailable, non-consented, coordinate-less, or stale-GPS responders."""
        ref_now = now or datetime.now(timezone.utc)
        if ref_now.tzinfo is None:
            ref_now = ref_now.replace(tzinfo=timezone.utc)

        eligible: list[ResponderRecord] = []
        rejected: list[RejectedResponder] = []

        for r in responders:
            if not r.is_available:
                rejected.append(
                    RejectedResponder(
                        responder_id=r.id,
                        username=r.username,
                        reason="not_available",
                    )
                )
                continue
            if not r.gps_consent:
                rejected.append(
                    RejectedResponder(
                        responder_id=r.id,
                        username=r.username,
                        reason="gps_consent_withdrawn",
                    )
                )
                continue
            if r.lat is None or r.lon is None:
                rejected.append(
                    RejectedResponder(
                        responder_id=r.id,
                        username=r.username,
                        reason="missing_coordinates",
                    )
                )
                continue
            if r.is_location_stale(now=ref_now, threshold_sec=stale_threshold_sec):
                rejected.append(
                    RejectedResponder(
                        responder_id=r.id,
                        username=r.username,
                        reason="stale_gps",
                    )
                )
                continue
            eligible.append(r)

        return eligible, rejected

    def rank_candidates(
        self,
        *,
        incident: IncidentRecord,
        responders: Sequence[ResponderRecord],
        zone_density_p_m2: float = 0.0,
        strategy: DispatchStrategy = "congestion_aware",
        required_role: Role | None = None,
        now: datetime | None = None,
        stale_threshold_sec: int | None = None,
    ) -> DispatchPlan:
        """Filter responders, estimate routes (OSRM or Haversine fallback), and rank candidates."""
        ref_now = now or datetime.now(timezone.utc)
        if ref_now.tzinfo is None:
            ref_now = ref_now.replace(tzinfo=timezone.utc)

        threshold = (
            stale_threshold_sec
            if stale_threshold_sec is not None
            else get_settings().gps_stale_threshold_seconds
        )
        eligible, rejected = self.filter_eligible(
            responders,
            now=ref_now,
            stale_threshold_sec=threshold,
        )

        if not eligible:
            return DispatchPlan(
                incident_id=incident.id,
                strategy=strategy,
                zone_density_p_m2=zone_density_p_m2,
                route_source="none",
                candidates=[],
                rejected=rejected,
            )

        inc_lat = incident.lat if incident.lat is not None else 0.0
        inc_lon = incident.lon if incident.lon is not None else 0.0

        routes = self.osrm_client.estimate_routes(
            incident_lat=inc_lat,
            incident_lon=inc_lon,
            responders=eligible,
        )
        if routes is None:
            routes = self.fallback_estimator.estimate_routes(
                incident_lat=inc_lat,
                incident_lon=inc_lon,
                responders=eligible,
            )
            plan_route_source: Literal["osrm_live", "haversine_fallback"] = "haversine_fallback"
        else:
            plan_route_source = "osrm_live"

        preferred_role = _infer_preferred_role(
            required_role=required_role,
            incident_title=incident.title,
        )

        raw_rows: list[dict[str, object]] = []
        etas_adj: list[float] = []
        for r in eligible:
            est = routes[r.id]
            eta_adj = self.adjust_eta_for_congestion(est.eta_base_sec, zone_density_p_m2)
            etas_adj.append(eta_adj)
            loc_ts = r.location_updated_at or ref_now
            if loc_ts.tzinfo is None:
                loc_ts = loc_ts.replace(tzinfo=timezone.utc)
            age_sec = max(0.0, (ref_now - loc_ts).total_seconds())
            staleness_norm = min(1.0, age_sec / max(1, threshold))
            workload_norm = 1.0 if r.assigned_incident_id is not None else 0.0
            skill_mismatch = _compute_skill_mismatch(
                responder_role=r.role,
                preferred_role=preferred_role,
            )
            raw_rows.append(
                {
                    "responder": r,
                    "estimate": est,
                    "eta_adjusted_sec": eta_adj,
                    "skill_mismatch": skill_mismatch,
                    "workload_norm": workload_norm,
                    "staleness_norm": staleness_norm,
                }
            )

        max_eta = max(etas_adj)

        scored: list[RankedCandidate] = []
        for row in raw_rows:
            r = row["responder"]
            est = row["estimate"]
            assert isinstance(r, ResponderRecord)
            assert isinstance(est, RouteEstimate)
            eta_adj = float(row["eta_adjusted_sec"])  # type: ignore[arg-type]
            skill_mismatch = float(row["skill_mismatch"])  # type: ignore[arg-type]
            workload_norm = float(row["workload_norm"])  # type: ignore[arg-type]
            staleness_norm = float(row["staleness_norm"])  # type: ignore[arg-type]

            eta_norm = max(0.0, min(1.0, eta_adj / max_eta)) if max_eta > 0.0 else 0.0
            score = (
                self.w1_eta * eta_norm
                + self.w2_skill * skill_mismatch
                + self.w3_workload * workload_norm
                + self.w4_staleness * staleness_norm
            )
            scored.append(
                RankedCandidate(
                    responder_id=r.id,
                    username=r.username,
                    full_name=r.full_name,
                    role=r.role,
                    eta_base_sec=round(est.eta_base_sec, 3),
                    eta_adjusted_sec=round(eta_adj, 3),
                    distance_m=round(est.distance_m, 3),
                    route_source=est.route_source,
                    score=round(score, 6),
                    eta_norm=round(eta_norm, 6),
                    skill_mismatch=round(skill_mismatch, 6),
                    workload_norm=round(workload_norm, 6),
                    staleness_norm=round(staleness_norm, 6),
                    rank=1,
                )
            )

        if strategy == "nearest_by_distance":
            scored.sort(key=lambda c: (c.distance_m, c.eta_base_sec, c.responder_id))
        else:
            scored.sort(key=lambda c: (c.score, c.eta_adjusted_sec, c.responder_id))

        ranked = [c.model_copy(update={"rank": idx}) for idx, c in enumerate(scored, start=1)]
        return DispatchPlan(
            incident_id=incident.id,
            strategy=strategy,
            zone_density_p_m2=zone_density_p_m2,
            route_source=plan_route_source,
            candidates=ranked,
            rejected=rejected,
        )
