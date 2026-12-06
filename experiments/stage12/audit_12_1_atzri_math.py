"""Stage 12.1 — ATZRI Mathematical Audit & Edge-Case Verification (Read-only on vision/atzri.py)."""
from __future__ import annotations

import json
import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from vision.atzri import ATZRIEngine, ATZRIWeights, EnvironmentSignal


def run_edge_cases() -> dict:
    results = {}
    w = ATZRIWeights().normalized()
    results["normalized_weights"] = {
        "wD": w.wD, "wO": w.wO, "wM": w.wM, "wF": w.wF, "wZ": w.wZ, "wE": w.wE, "wP": w.wP,
        "sum_primary": round(w.wD + w.wO + w.wM + w.wF + w.wZ + w.wE + w.wP, 12),
        "env_weight": w.env_weight,
    }

    # 1. All factors zero (fresh calm env)
    eng = ATZRIEngine()
    calm = EnvironmentSignal(available=True, stale=False, temperature_c=20.0, humidity_pct=40.0, us_aqi=30.0, severe_weather=False, quality=1.0)
    a0 = eng.assess_zone(zone_id="z0", zone_name="z0", zone_type="normal", occupancy=0, max_occupancy=20, density_sqm=0.0, density_limit=3.5, motion_anomaly=0.0, flow_inconsistency=0.0, reliability=1.0, environment=calm)
    results["all_zero"] = {"score": a0.score, "level": a0.level, "camera_score": a0.camera_score, "env_contribution": a0.env_contribution}

    # 2. All factors max (restricted + max occ/dens/motion/flow + severe fresh env)
    sev = EnvironmentSignal(available=True, stale=False, temperature_c=45.0, humidity_pct=80.0, us_aqi=300.0, severe_weather=True, quality=1.0)
    eng2 = ATZRIEngine()
    a_max = eng2.assess_zone(zone_id="zm", zone_name="zm", zone_type="restricted", occupancy=50, max_occupancy=20, density_sqm=10.0, density_limit=3.5, motion_anomaly=1.0, flow_inconsistency=1.0, reliability=1.0, environment=sev)
    results["all_max_restricted_step0"] = {"score": a_max.score, "level": a_max.level, "camera_score": a_max.camera_score, "env_contribution": a_max.env_contribution}

    # 3. Normal zone ceiling (Z=0, E=0 even at max D, O, M, F, P=1)
    eng_norm = ATZRIEngine()
    for _ in range(15):
        an = eng_norm.assess_zone(zone_id="zn", zone_name="zn", zone_type="normal", occupancy=20, max_occupancy=20, density_sqm=3.5, density_limit=3.5, motion_anomaly=1.0, flow_inconsistency=1.0, reliability=1.0, environment=calm)
    results["normal_zone_max_ceiling_calm_env"] = {"score": an.score, "level": an.level, "camera_score": an.camera_score, "P": an.components["P"]}

    # 4. One factor max (only motion_anomaly=1.0)
    eng3 = ATZRIEngine()
    a_one = eng3.assess_zone(zone_id="z1", zone_name="z1", zone_type="normal", occupancy=0, max_occupancy=20, density_sqm=0.0, density_limit=3.5, motion_anomaly=1.0, flow_inconsistency=0.0, reliability=1.0, environment=calm)
    results["one_factor_max_motion"] = {"score": a_one.score, "level": a_one.level, "camera_score": a_one.camera_score}

    # 5. Env missing vs fresh vs stale on identical camera inputs
    miss = EnvironmentSignal(available=False, stale=True)
    stale_sev = EnvironmentSignal(available=True, stale=True, temperature_c=45.0, humidity_pct=80.0, us_aqi=300.0, severe_weather=True, quality=0.4)
    e_m = ATZRIEngine().assess_zone(zone_id="em", zone_name="em", zone_type="normal", occupancy=10, max_occupancy=20, density_sqm=1.75, density_limit=3.5, motion_anomaly=0.5, flow_inconsistency=0.5, reliability=1.0, environment=miss)
    e_f = ATZRIEngine().assess_zone(zone_id="ef", zone_name="ef", zone_type="normal", occupancy=10, max_occupancy=20, density_sqm=1.75, density_limit=3.5, motion_anomaly=0.5, flow_inconsistency=0.5, reliability=1.0, environment=sev)
    e_s = ATZRIEngine().assess_zone(zone_id="es", zone_name="es", zone_type="normal", occupancy=10, max_occupancy=20, density_sqm=1.75, density_limit=3.5, motion_anomaly=0.5, flow_inconsistency=0.5, reliability=1.0, environment=stale_sev)
    results["env_modes"] = {
        "missing": {"score": e_m.score, "env_contribution": e_m.env_contribution, "env_status": e_m.env_status, "reasons": e_m.reasons},
        "fresh_severe": {"score": e_f.score, "env_contribution": e_f.env_contribution, "env_status": e_f.env_status},
        "stale_severe": {"score": e_s.score, "env_contribution": e_s.env_contribution, "env_status": e_s.env_status},
    }

    # 6. Negative / out-of-range inputs
    eng_neg = ATZRIEngine()
    a_neg = eng_neg.assess_zone(zone_id="neg", zone_name="neg", zone_type="normal", occupancy=-5, max_occupancy=20, density_sqm=-2.0, density_limit=3.5, motion_anomaly=-1.0, flow_inconsistency=2.5, reliability=-0.5, environment=calm)
    results["negative_inputs"] = {"score": a_neg.score, "camera_score": a_neg.camera_score, "components": a_neg.components}

    # 7. Sensor disconnect (reliability=0.0) after high score
    eng_disc = ATZRIEngine()
    a_hi = eng_disc.assess_zone(zone_id="disc", zone_name="disc", zone_type="restricted", occupancy=20, max_occupancy=20, density_sqm=3.5, density_limit=3.5, motion_anomaly=0.9, flow_inconsistency=0.9, reliability=1.0, environment=calm)
    a_drop = eng_disc.assess_zone(zone_id="disc", zone_name="disc", zone_type="restricted", occupancy=0, max_occupancy=20, density_sqm=0.0, density_limit=3.5, motion_anomaly=0.0, flow_inconsistency=0.0, reliability=0.0, environment=calm)
    results["sensor_disconnect_reliability_0"] = {"before": a_hi.score, "after_1_step_zero_rel": a_drop.score}

    # 8. Reproducibility check (two independent engines, identical sequence)
    seq_a, seq_b = [], []
    ea, eb = ATZRIEngine(), ATZRIEngine()
    for t in range(10):
        ra = ea.assess_zone(zone_id="rep", zone_name="rep", zone_type="entry_exit", occupancy=5 + t, max_occupancy=20, density_sqm=1.0 + 0.2 * t, density_limit=3.5, motion_anomaly=0.3, flow_inconsistency=0.4, reliability=1.0, environment=calm)
        rb = eb.assess_zone(zone_id="rep", zone_name="rep", zone_type="entry_exit", occupancy=5 + t, max_occupancy=20, density_sqm=1.0 + 0.2 * t, density_limit=3.5, motion_anomaly=0.3, flow_inconsistency=0.4, reliability=1.0, environment=calm)
        seq_a.append((ra.score, ra.level))
        seq_b.append((rb.score, rb.level))
    results["reproducible_identical"] = (seq_a == seq_b)

    with open("experiments/stage12/stage12_1_math_audit.json", "w") as f:
        json.dump(results, f, indent=2)
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    run_edge_cases()
