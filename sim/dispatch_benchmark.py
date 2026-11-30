"""Deterministic Phase 5 dispatch benchmark simulator for Aegis Crowd Safety.

Models a congested bathing-ghat venue using a simulated OSRM-style routing
cost model (``route_source="simulated_osrm_model"``, ``is_simulated=True``).
Compares ``nearest_by_distance`` against ``congestion_aware`` dispatch.

All metrics produced by this module are SIMULATED; live OSRM and field
performance are NOT VERIFIED.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from typing import Any

ROUTE_SOURCE = "simulated_osrm_model"
WALKING_SPEED_MPS = 1.35
ESCALATION_THRESHOLD_S = 110.0


@dataclass(frozen=True)
class SimulatedCandidate:
    """Simulated responder candidate for a single emergency event."""

    responder_id: str
    zone_id: str
    distance_m: float
    congestion_factor: float
    is_blocked: bool
    blocked_penalty_s: float
    ack_delay_s: float

    @property
    def base_eta_s(self) -> float:
        return self.distance_m / WALKING_SPEED_MPS

    @property
    def congestion_penalty_s(self) -> float:
        corridor_delay = self.base_eta_s * max(0.0, self.congestion_factor - 1.0)
        return corridor_delay + (self.blocked_penalty_s if self.is_blocked else 0.0)

    @property
    def effective_eta_s(self) -> float:
        return self.base_eta_s + self.congestion_penalty_s


def _generate_candidates(
    rng: random.Random,
    num_responders: int = 6,
) -> list[SimulatedCandidate]:
    """Generate a deterministic set of responder candidates for one emergency."""
    ghat_zones = (
        "ghat-north",
        "ghat-central",
        "ghat-south",
        "bridge-east",
        "plaza-west",
        "medical-tent",
    )
    candidates: list[SimulatedCandidate] = []

    for idx in range(num_responders):
        zone_id = ghat_zones[idx % len(ghat_zones)]
        # Closer responders in the core ghat zones are much more likely to face
        # dense crowd bottlenecks or temporary barricade blocks.
        distance_m = rng.uniform(35.0, 260.0)
        near_core = distance_m < 120.0
        is_blocked = rng.random() < (0.42 if near_core else 0.12)
        if near_core:
            congestion_factor = rng.uniform(1.8, 4.2)
        else:
            congestion_factor = rng.uniform(1.0, 2.1)

        blocked_penalty_s = rng.uniform(45.0, 110.0) if is_blocked else 0.0
        ack_delay_s = rng.uniform(8.0, 26.0)

        candidates.append(
            SimulatedCandidate(
                responder_id=f"resp-{idx + 1:02d}",
                zone_id=zone_id,
                distance_m=distance_m,
                congestion_factor=congestion_factor,
                is_blocked=is_blocked,
                blocked_penalty_s=blocked_penalty_s,
                ack_delay_s=ack_delay_s,
            )
        )
    return candidates


def _aggregate_policy_metrics(
    selected: list[SimulatedCandidate],
) -> dict[str, Any]:
    """Compute summary dispatch metrics for a list of selected candidates."""
    total = len(selected)
    if total == 0:
        return {
            "mean_eta_s": 0.0,
            "mean_congestion_penalty_s": 0.0,
            "blocked_or_congested_count": 0,
            "mean_time_to_ack_s": 0.0,
            "escalation_hit_rate": 0.0,
        }

    etas = [c.effective_eta_s for c in selected]
    penalties = [c.congestion_penalty_s for c in selected]
    ack_times = [c.ack_delay_s for c in selected]
    blocked_or_congested = sum(
        1 for c in selected if c.is_blocked or c.congestion_factor >= 2.0
    )
    escalations = sum(
        1
        for c in selected
        if (c.effective_eta_s + c.ack_delay_s) > ESCALATION_THRESHOLD_S
    )

    return {
        "mean_eta_s": round(sum(etas) / total, 2),
        "mean_congestion_penalty_s": round(sum(penalties) / total, 2),
        "blocked_or_congested_count": blocked_or_congested,
        "mean_time_to_ack_s": round(sum(ack_times) / total, 2),
        "escalation_hit_rate": round(escalations / total, 4),
    }


def run_phase5_dispatch_comparison(
    seed: int = 42,
    num_emergencies: int = 120,
) -> dict[str, Any]:
    """Run a deterministic simulated dispatch comparison on a congested bathing-ghat venue.

    Compares ``nearest_by_distance`` vs ``congestion_aware`` across ``num_emergencies``
    synthetic incidents. Results are strictly SIMULATED.
    """
    rng = random.Random(seed)

    nearest_selected: list[SimulatedCandidate] = []
    congestion_selected: list[SimulatedCandidate] = []

    for _ in range(num_emergencies):
        candidates = _generate_candidates(rng)
        nearest = min(candidates, key=lambda c: c.distance_m)
        congestion_aware = min(candidates, key=lambda c: c.effective_eta_s)
        nearest_selected.append(nearest)
        congestion_selected.append(congestion_aware)

    nearest_metrics = _aggregate_policy_metrics(nearest_selected)
    congestion_metrics = _aggregate_policy_metrics(congestion_selected)

    eta_reduction_s = round(
        nearest_metrics["mean_eta_s"] - congestion_metrics["mean_eta_s"], 2
    )
    eta_reduction_pct = (
        round((eta_reduction_s / nearest_metrics["mean_eta_s"]) * 100.0, 2)
        if nearest_metrics["mean_eta_s"] > 0
        else 0.0
    )
    penalty_reduction_s = round(
        nearest_metrics["mean_congestion_penalty_s"]
        - congestion_metrics["mean_congestion_penalty_s"],
        2,
    )
    escalation_reduction = round(
        nearest_metrics["escalation_hit_rate"]
        - congestion_metrics["escalation_hit_rate"],
        4,
    )

    return {
        "seed": seed,
        "venue": "congested_bathing_ghat_sim",
        "is_simulated": True,
        "status": "SIMULATED",
        "route_source": ROUTE_SOURCE,
        "live_osrm_verification": "NOT VERIFIED",
        "field_performance_verification": "NOT VERIFIED",
        "disclaimer": (
            "SIMULATED results only. Live OSRM routing and field performance "
            "are NOT VERIFIED."
        ),
        "num_emergencies": num_emergencies,
        "escalation_threshold_s": ESCALATION_THRESHOLD_S,
        "policies": {
            "nearest_by_distance": nearest_metrics,
            "congestion_aware": congestion_metrics,
        },
        "improvement": {
            "eta_reduction_s": eta_reduction_s,
            "eta_reduction_pct": eta_reduction_pct,
            "congestion_penalty_reduction_s": penalty_reduction_s,
            "escalation_hit_rate_reduction": escalation_reduction,
        },
    }


if __name__ == "__main__":
    print(json.dumps(run_phase5_dispatch_comparison(seed=42), indent=2))
