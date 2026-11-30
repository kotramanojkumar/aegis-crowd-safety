"""Unit tests for Phase 5 deterministic dispatch benchmark simulator."""

from __future__ import annotations

from sim.dispatch_benchmark import run_phase5_dispatch_comparison


def test_dispatch_comparison_is_deterministic() -> None:
    first = run_phase5_dispatch_comparison(seed=42)
    second = run_phase5_dispatch_comparison(seed=42)
    assert first == second


def test_dispatch_comparison_marks_simulated_and_unverified() -> None:
    report = run_phase5_dispatch_comparison(seed=42)
    assert report["is_simulated"] is True
    assert report["status"] == "SIMULATED"
    assert report["route_source"] == "simulated_osrm_model"
    assert report["live_osrm_verification"] == "NOT VERIFIED"
    assert report["field_performance_verification"] == "NOT VERIFIED"
    assert "SIMULATED" in report["disclaimer"]
    assert "NOT VERIFIED" in report["disclaimer"]


def test_congestion_aware_improves_eta_and_congestion_penalty() -> None:
    report = run_phase5_dispatch_comparison(seed=42)
    nearest = report["policies"]["nearest_by_distance"]
    congestion = report["policies"]["congestion_aware"]

    assert congestion["mean_eta_s"] < nearest["mean_eta_s"]
    assert (
        congestion["mean_congestion_penalty_s"]
        < nearest["mean_congestion_penalty_s"]
    )
    assert (
        congestion["blocked_or_congested_count"]
        <= nearest["blocked_or_congested_count"]
    )
    assert congestion["escalation_hit_rate"] <= nearest["escalation_hit_rate"]
    assert report["improvement"]["eta_reduction_s"] > 0
    assert report["improvement"]["eta_reduction_pct"] > 0
    assert report["improvement"]["congestion_penalty_reduction_s"] > 0
