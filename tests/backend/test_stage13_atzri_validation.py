"""Stage 13.1 & 13.2 — ATZRI input clamping, boundary validation, and normal-zone ceiling tests."""
from __future__ import annotations

from vision.atzri import ATZRIEngine, EnvironmentSignal


def test_atzri_negative_o_and_d_clamped_to_zero():
    eng = ATZRIEngine()
    calm = EnvironmentSignal(available=True, stale=False, temperature_c=22.0, humidity_pct=45.0, us_aqi=30.0, quality=1.0)
    az = eng.assess_zone(
        zone_id="z_neg",
        zone_name="Negative Test",
        zone_type="normal",
        occupancy=-5,
        max_occupancy=20,
        density_sqm=-2.0,
        density_limit=3.5,
        motion_anomaly=-1.0,
        flow_inconsistency=-0.5,
        reliability=1.0,
        environment=calm,
    )
    assert az.components["O"] == 0.0
    assert az.components["D"] == 0.0
    assert az.components["M"] == 0.0
    assert az.components["F"] == 0.0
    assert az.camera_score == 0.0
    assert az.score == 0.0
    assert az.level == "LOW"


def test_atzri_zero_normal_max_and_out_of_range_inputs():
    calm = EnvironmentSignal(available=True, stale=False, temperature_c=22.0, humidity_pct=45.0, us_aqi=30.0, quality=1.0)
    # Zero
    az0 = ATZRIEngine().assess_zone(
        zone_id="z0", zone_name="z0", zone_type="normal",
        occupancy=0, max_occupancy=20, density_sqm=0.0, density_limit=3.5,
        motion_anomaly=0.0, flow_inconsistency=0.0, reliability=1.0, environment=calm,
    )
    assert az0.score == 0.0 and az0.level == "LOW"

    # Normal (identical to historical behavior)
    az_norm = ATZRIEngine().assess_zone(
        zone_id="zn", zone_name="zn", zone_type="normal",
        occupancy=10, max_occupancy=20, density_sqm=1.75, density_limit=3.5,
        motion_anomaly=0.5, flow_inconsistency=0.5, reliability=1.0, environment=calm,
    )
    assert az_norm.score == 32.5 and az_norm.level == "MODERATE"

    # Out-of-range upper/invalid divisor inputs
    az_oob = ATZRIEngine().assess_zone(
        zone_id="zo", zone_name="zo", zone_type="restricted",
        occupancy=999, max_occupancy=0, density_sqm=99.0, density_limit=0.0,
        motion_anomaly=2.5, flow_inconsistency=3.0, reliability=5.0, environment=None,
    )
    assert az_oob.components["O"] == 1.0
    assert az_oob.components["D"] == 1.0
    assert az_oob.components["M"] == 1.0
    assert az_oob.components["F"] == 1.0
    assert az_oob.components["Z"] == 1.0
    assert 0.0 <= az_oob.score <= 100.0
    assert az_oob.env_status == "missing"
    assert az_oob.env_contribution == 0.0


def test_atzri_normal_zone_camera_ceiling_is_75():
    calm = EnvironmentSignal(available=True, stale=False, temperature_c=22.0, humidity_pct=45.0, us_aqi=30.0, quality=1.0)
    eng = ATZRIEngine()
    az = None
    for _ in range(20):
        az = eng.assess_zone(
            zone_id="z_ceil", zone_name="Normal Ceiling", zone_type="normal",
            occupancy=20, max_occupancy=20, density_sqm=3.5, density_limit=3.5,
            motion_anomaly=1.0, flow_inconsistency=1.0, reliability=1.0, environment=calm,
        )
    assert az is not None
    assert az.components["Z"] == 0.0
    assert az.components["E"] == 0.0
    assert az.components["P"] == 1.0
    assert az.camera_score == 75.0
    assert az.score <= 75.0
