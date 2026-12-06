import csv
import json
import math
import statistics
import time
from pathlib import Path

from vision.atzri import ATZRIEngine, ATZRIWeights, EnvironmentSignal
from vision.predictive_ai import PredictiveCongestionEngine, ZoneObservation

# --- Stage 7.6: ATZRI 6-Config Ablation & 12-Scenario Matrix ---
env_fresh = EnvironmentSignal(available=True, stale=False, source="open-meteo", heat_index_c=40.5, us_aqi=195, weather_code=95, quality=1.0)
env_stale = EnvironmentSignal(available=True, stale=True, source="open-meteo", heat_index_c=40.5, us_aqi=195, weather_code=95, quality=0.4)
env_missing = EnvironmentSignal(available=False, stale=True)

ablation_configs = [
    ("A_Occupancy_Only", ATZRIWeights(wD=0.0, wO=1.0, wM=0.0, wF=0.0, wZ=0.0, wE=0.0, wP=0.0), env_missing),
    ("B_Occ_Plus_Density", ATZRIWeights(wD=0.5, wO=0.5, wM=0.0, wF=0.0, wZ=0.0, wE=0.0, wP=0.0), env_missing),
    ("C_Occ_Plus_Motion_Flow", ATZRIWeights(wD=0.0, wO=0.4, wM=0.3, wF=0.3, wZ=0.0, wE=0.0, wP=0.0), env_missing),
    ("D_Vision7_No_Env", ATZRIWeights(), env_missing),
    ("E_Vision7_Stale_Env", ATZRIWeights(), env_stale),
    ("F_Complete_ATZRI", ATZRIWeights(), env_fresh),
]

# Controlled multi-hazard synthetic scenarios (10 steps each)
scenarios_12 = [
    ("01_normal_pedestrian", dict(zone_type="normal", occ=5, cap=20, dens=0.5, dlim=3.0, mot=0.1, flow=0.1, rel=1.0, env=env_missing), "LOW"),
    ("02_high_occupancy", dict(zone_type="normal", occ=17, cap=20, dens=2.6, dlim=3.0, mot=0.3, flow=0.2, rel=1.0, env=env_missing), "MODERATE+"),
    ("03_rapid_accumulation", dict(zone_type="normal", occ=19, cap=20, dens=2.9, dlim=3.0, mot=0.6, flow=0.5, rel=1.0, env=env_missing), "HIGH+"),
    ("04_subcap_counterflow", dict(zone_type="normal", occ=8, cap=20, dens=1.2, dlim=3.0, mot=0.8, flow=0.9, rel=1.0, env=env_missing), "MODERATE+"),
    ("05_exit_bottleneck", dict(zone_type="entry_exit", occ=18, cap=20, dens=2.8, dlim=3.0, mot=0.75, flow=0.85, rel=1.0, env=env_missing), "HIGH+"),
    ("06_flow_collapse", dict(zone_type="entry_exit", occ=20, cap=20, dens=3.2, dlim=3.0, mot=0.9, flow=0.95, rel=1.0, env=env_missing), "CRITICAL"),
    ("07_stationary_crowd", dict(zone_type="normal", occ=18, cap=20, dens=2.9, dlim=3.0, mot=0.1, flow=0.6, rel=1.0, env=env_missing), "MODERATE+"),
    ("08_restricted_intrusion", dict(zone_type="restricted", occ=2, cap=10, dens=0.4, dlim=2.0, mot=0.3, flow=0.1, rel=1.0, env=env_missing), "MODERATE+"),
    ("09_env_heat_aqi_hazard", dict(zone_type="normal", occ=15, cap=20, dens=2.3, dlim=3.0, mot=0.5, flow=0.5, rel=1.0, env=env_fresh), "HIGH+"),
    ("10_low_reliability_cam", dict(zone_type="normal", occ=15, cap=20, dens=2.3, dlim=3.0, mot=0.5, flow=0.5, rel=0.2, env=env_missing), "DAMPED"),
    ("11_stale_env_hazard", dict(zone_type="normal", occ=15, cap=20, dens=2.3, dlim=3.0, mot=0.5, flow=0.5, rel=1.0, env=env_stale), "ATTENUATED"),
    ("12_missing_env_critical", dict(zone_type="restricted", occ=16, cap=20, dens=2.8, dlim=3.0, mot=0.75, flow=0.8, rel=1.0, env=env_missing), "CRITICAL"),
]

ablation_rows = []
for cfg_name, weights, cfg_env in ablation_configs:
    # Run on multi-hazard scenario (occ=16/20, restricted, motion=0.75, flow=0.8) + sub-capacity counterflow
    for sc_label, kw in [
        ("multi_hazard_restricted", dict(zone_type="restricted", occ=16, cap=20, dens=2.8, dlim=3.0, mot=0.75, flow=0.80, rel=0.95)),
        ("subcap_counterflow", dict(zone_type="normal", occ=8, cap=20, dens=1.2, dlim=3.0, mot=0.80, flow=0.90, rel=1.0)),
    ]:
        eng = ATZRIEngine(weights=weights)
        az = None
        for _ in range(8):
            az = eng.assess_zone(
                zone_id="z-ab",
                zone_name="Test Zone",
                zone_type=kw["zone_type"],
                occupancy=kw["occ"],
                max_occupancy=kw["cap"],
                density_sqm=kw["dens"],
                density_limit=kw["dlim"],
                motion_anomaly=kw["mot"],
                flow_inconsistency=kw["flow"],
                reliability=kw["rel"],
                environment=cfg_env,
            )
        assert az is not None
        ablation_rows.append({
            "configuration": cfg_name,
            "scenario": sc_label,
            "final_score": az.score,
            "level": az.level,
            "camera_score": round(az.camera_score, 2),
            "env_contribution": az.env_contribution,
            "reasons_count": len(az.reasons),
        })

matrix_rows = []
for sc_name, kw, expected in scenarios_12:
    eng = ATZRIEngine()
    t0 = time.perf_counter()
    az = None
    for _ in range(8):
        az = eng.assess_zone(
            zone_id=sc_name,
            zone_name=sc_name,
            zone_type=kw["zone_type"],
            occupancy=kw["occ"],
            max_occupancy=kw["cap"],
            density_sqm=kw["dens"],
            density_limit=kw["dlim"],
            motion_anomaly=kw["mot"],
            flow_inconsistency=kw["flow"],
            reliability=kw["rel"],
            environment=kw["env"],
        )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    assert az is not None
    matrix_rows.append({
        "scenario": sc_name,
        "expected": expected,
        "score": az.score,
        "level": az.level,
        "camera_score": round(az.camera_score, 2),
        "env_contribution": az.env_contribution,
        "env_status": az.env_status,
        "elapsed_8_steps_ms": elapsed_ms,
        "reasons": az.reasons,
    })

# --- Stage 7.7: Predictive AI Chronological Held-Out Evaluation vs Baselines ---
# Synthetic chronological occupancy series: ramp up, plateau, surge, decay (45 steps)
series = [
    4, 5, 5, 6, 7, 8, 9, 10, 11, 13, 14, 15, 16, 17, 18,
    18, 19, 19, 20, 21, 22, 23, 25, 26, 27, 28, 28, 27, 26, 24,
    22, 20, 18, 16, 15, 13, 12, 10, 9, 8, 7, 6, 6, 5, 5,
]
pred_eng = PredictiveCongestionEngine()
# Compare 1-step-ahead forecast (horizon=1 min, ~1.5 steps) against Persistence and 5-step Moving Average
errs_atzri, errs_pers, errs_ma = [], [], []
covered = 0
eval_count = 0

for t_idx in range(len(series) - 2):
    occ = series[t_idx]
    inflow = max(0, series[t_idx] - series[t_idx - 1]) if t_idx > 0 else 1
    outflow = max(0, series[t_idx - 1] - series[t_idx]) if t_idx > 0 else 0
    obs = ZoneObservation(
        zone_id="z-pred-eval",
        occupancy=occ,
        capacity=30,
        density_sqm=occ / 15.0,
        inflow=inflow,
        outflow=outflow,
        avg_speed=0.4,
        counterflow_ratio=0.1,
        stationary_accumulation=False,
    )
    res = pred_eng.push_and_predict(obs, horizons_min=(1, 3, 5))
    # Chronological held-out target: t_idx + 2 (approx 1-min horizon = 1.5 steps)
    if t_idx >= 14:  # after 15-step chronological warmup
        actual_next = series[t_idx + 2]
        h1 = res["horizons"][0]
        pred_occ = h1["predicted_occupancy"]
        band = h1["heuristic_uncertainty_band"]
        ma5 = round(sum(series[max(0, t_idx - 4) : t_idx + 1]) / min(5, t_idx + 1))

        errs_atzri.append(abs(pred_occ - actual_next))
        errs_pers.append(abs(occ - actual_next))
        errs_ma.append(abs(ma5 - actual_next))
        if band and band[0] <= actual_next <= band[1]:
            covered += 1
        eval_count += 1

pred_summary = {
    "series_length": len(series),
    "warmup_steps": 15,
    "held_out_eval_steps": eval_count,
    "horizons_default": [1, 3, 5],
    "predictive_engine": {
        "mae": round(statistics.mean(errs_atzri), 3),
        "rmse": round(math.sqrt(sum(e * e for e in errs_atzri) / len(errs_atzri)), 3),
        "heuristic_band_empirical_coverage": round(covered / eval_count, 3),
    },
    "persistence_baseline": {
        "mae": round(statistics.mean(errs_pers), 3),
        "rmse": round(math.sqrt(sum(e * e for e in errs_pers) / len(errs_pers)), 3),
    },
    "moving_avg_5_baseline": {
        "mae": round(statistics.mean(errs_ma), 3),
        "rmse": round(math.sqrt(sum(e * e for e in errs_ma) / len(errs_ma)), 3),
    },
}

out = {"atzri_ablation": ablation_rows, "atzri_12_scenarios": matrix_rows, "predictive_eval": pred_summary}
Path("experiments/stage7/stage7_6_7_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
with open("experiments/stage7/stage7_6_ablation.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(ablation_rows[0].keys()))
    w.writeheader()
    w.writerows(ablation_rows)

print("ABLATIONS:", json.dumps(ablation_rows, indent=2))
print("PREDICTIVE:", json.dumps(pred_summary, indent=2))
