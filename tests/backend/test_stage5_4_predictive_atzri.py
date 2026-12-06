"""Stage 5.4: Predictive risk forecasting, insufficient-data guard, heuristic uncertainty band, and early-warning tests."""
from __future__ import annotations

from vision.predictive_ai import PredictiveCongestionEngine, ZoneObservation, evaluate_early_warnings


def test_stage54_forecast_insufficient_data_and_early_warnings():
    eng = PredictiveCongestionEngine()
    # First 4 samples -> insufficient_data, no fabricated predicted_occupancy
    for i in range(4):
        res = eng.push_and_predict(ZoneObservation(zone_id="z54", occupancy=5 + i, capacity=10, density_sqm=1.0, inflow=2, outflow=0, avg_speed=0.2, counterflow_ratio=0.0, stationary_accumulation=False))
        assert res["status"] == "insufficient_data"
        assert res["samples_used"] == i + 1
        assert res["horizons"][0]["predicted_occupancy"] is None
        assert res["horizons"][0]["heuristic_uncertainty_band"] is None

    # 5th sample -> ready with heuristic uncertainty band & early warnings
    res5 = eng.push_and_predict(
        ZoneObservation(
            zone_id="z54",
            occupancy=9,
            capacity=10,
            density_sqm=1.8,
            inflow=4,
            outflow=0,
            avg_speed=0.05,
            counterflow_ratio=0.4,
            stationary_accumulation=True,
        )
    )
    assert res5["status"] == "ready"
    assert res5["samples_used"] == 5
    assert res5["horizons"][0]["predicted_occupancy"] is not None
    assert len(res5["horizons"][0]["heuristic_uncertainty_band"]) == 2
    assert res5["horizons"][0]["uncertainty_basis"] == "residual_rmse_heuristic"

    warns = evaluate_early_warnings(
        {
            "occupancy_growth_rate": 0.5,
            "density_trend": "rising",
            "capacity_utilization": 0.9,
            "counterflow_detected": True,
            "counterflow_ratio": 0.4,
            "bottleneck_detected": True,
            "env_contribution": 10.0,
            "env_status": "fresh",
        },
        res5,
    )
    w_types = {w["type"] for w in warns}
    assert {"rapid_occupancy_growth", "increasing_density", "counterflow_escalation", "bottleneck_development", "environmental_risk_escalation"}.issubset(w_types)
