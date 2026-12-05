"""Tests for Phase 2.3: Environmental Intelligence Integration with ATZRI."""
from __future__ import annotations

from vision.atzri import ATZRIEngine, ATZRIWeights, EnvironmentSignal, compute_heat_index_c


def test_normal_and_extreme_environment_contributions():
    eng_cam = ATZRIEngine()
    eng_env = ATZRIEngine()

    normal_env = EnvironmentSignal(
        available=True,
        stale=False,
        fetched_at="2026-12-05T17:00:00Z",
        temperature_c=23.0,
        apparent_temperature_c=23.0,
        humidity_pct=50.0,
        us_aqi=35.0,
        weather_code=0,
        quality=1.0,
    )
    a_cam = eng_cam.assess_zone(
        zone_id="z1", zone_name="Lobby", zone_type="normal",
        occupancy=10, max_occupancy=30, density_sqm=0.5, density_limit=3.5,
        motion_anomaly=0.1, flow_inconsistency=0.1,
    )
    a_norm = eng_env.assess_zone(
        zone_id="z1", zone_name="Lobby", zone_type="normal",
        occupancy=10, max_occupancy=30, density_sqm=0.5, density_limit=3.5,
        motion_anomaly=0.1, flow_inconsistency=0.1, environment=normal_env,
    )
    assert a_norm.env_status == "fresh"
    assert a_norm.env_contribution == 0.0
    assert a_norm.score == a_cam.score

    extreme_env = EnvironmentSignal(
        available=True,
        stale=False,
        fetched_at="2026-12-05T17:05:00Z",
        temperature_c=41.0,
        apparent_temperature_c=44.0,
        humidity_pct=75.0,
        us_aqi=240.0,
        weather_code=95,
        severe_weather=True,
        quality=1.0,
    )
    a_ext = eng_env.assess_zone(
        zone_id="z2", zone_name="Plaza", zone_type="normal",
        occupancy=18, max_occupancy=30, density_sqm=1.8, density_limit=3.5,
        motion_anomaly=0.2, flow_inconsistency=0.2, environment=extreme_env,
    )
    assert a_ext.env_contribution > 10.0
    assert a_ext.score > a_ext.camera_score
    assert "Env" in a_ext.components and a_ext.components["Env"] >= 0.9


def test_stale_and_missing_environment_never_treated_as_zero_risk():
    eng = ATZRIEngine()
    missing = EnvironmentSignal(available=False, stale=True, quality=0.0)
    a_miss = eng.assess_zone(
        zone_id="zm", zone_name="Gate", zone_type="normal",
        occupancy=10, max_occupancy=30, density_sqm=0.5, density_limit=3.5,
        motion_anomaly=0.0, flow_inconsistency=0.0, environment=missing,
    )
    assert a_miss.env_status == "missing"
    assert a_miss.env_quality == 0.0
    assert any("missing" in r.lower() for r in a_miss.reasons)

    stale_hot = EnvironmentSignal(
        available=True, stale=True, fetched_at="2026-12-05T16:00:00Z",
        temperature_c=40.0, apparent_temperature_c=42.0, humidity_pct=65.0, quality=0.4,
    )
    fresh_hot = EnvironmentSignal(
        available=True, stale=False, fetched_at="2026-12-05T17:00:00Z",
        temperature_c=40.0, apparent_temperature_c=42.0, humidity_pct=65.0, quality=1.0,
    )
    a_stale = ATZRIEngine().assess_zone(
        zone_id="zs", zone_name="Gate", zone_type="normal",
        occupancy=10, max_occupancy=30, density_sqm=0.5, density_limit=3.5,
        motion_anomaly=0.0, flow_inconsistency=0.0, environment=stale_hot,
    )
    a_fresh = ATZRIEngine().assess_zone(
        zone_id="zf", zone_name="Gate", zone_type="normal",
        occupancy=10, max_occupancy=30, density_sqm=0.5, density_limit=3.5,
        motion_anomaly=0.0, flow_inconsistency=0.0, environment=fresh_hot,
    )
    assert a_stale.env_status == "stale"
    assert a_stale.env_contribution < a_fresh.env_contribution


def test_calm_weather_never_overrides_critical_camera_condition():
    calm_env = EnvironmentSignal(
        available=True, stale=False, temperature_c=20.0, apparent_temperature_c=20.0,
        humidity_pct=45.0, us_aqi=20.0, weather_code=0, quality=1.0,
    )
    eng_base = ATZRIEngine(ATZRIWeights())
    eng_calm = ATZRIEngine(ATZRIWeights())
    for _ in range(8):
        az_base = eng_base.assess_zone(
            zone_id="zcrit", zone_name="Danger Vault", zone_type="danger",
            occupancy=28, max_occupancy=30, density_sqm=3.4, density_limit=3.5,
            motion_anomaly=0.9, flow_inconsistency=0.9,
        )
        az_calm = eng_calm.assess_zone(
            zone_id="zcrit", zone_name="Danger Vault", zone_type="danger",
            occupancy=28, max_occupancy=30, density_sqm=3.4, density_limit=3.5,
            motion_anomaly=0.9, flow_inconsistency=0.9, environment=calm_env,
        )
    assert az_calm.camera_score >= 75.0
    assert az_calm.score == az_base.score
    assert az_calm.level == "CRITICAL"


def test_thermal_variables_not_double_counted():
    hi = compute_heat_index_c(35.0, 60.0)
    assert hi is not None and hi > 35.0
    env = EnvironmentSignal(
        available=True, stale=False, temperature_c=35.0, humidity_pct=60.0,
        apparent_temperature_c=hi, us_aqi=None, weather_code=0, quality=0.7,
    )
    risk, subs = env.normalized_risk()
    assert risk is not None and subs["thermal"] is not None
    # Single thermal factor should not exceed 1.0 even when T, RH, and apparent_T are all elevated
    assert 0.0 <= risk <= 1.0
