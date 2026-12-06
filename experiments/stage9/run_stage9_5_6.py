import json
import math
import random
import statistics
from pathlib import Path
import cv2

from vision.analytics import CrowdAnalyticsEngine, TripwireConfig, ZoneConfig
from vision.atzri import ATZRIEngine, ATZRIWeights, EnvironmentSignal
from vision.motion import PerZoneMotionAnalyzer
from vision.pipeline import PersonTracker
from vision.predictive_ai import PredictiveCongestionEngine, ZoneObservation

OUT = Path("experiments/stage9")
OUT.mkdir(parents=True, exist_ok=True)

# --- Stage 9.5: ATZRI on Human-Labelled Sample Videos (separate from synthetic!) ---
tracker = PersonTracker("models/person-detector.pt")
z_corridor = ZoneConfig(
    id="z-vid",
    name="Video Corridor",
    zone_type="normal",
    polygon_norm=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
    area_sqm=25.0,
    max_occupancy=20,
    density_limit=3.0,
    dwell_limit_sec=60,
    is_calibrated=True,
)
tw_center = TripwireConfig(id="tw-vid", name="Center", line_norm=[[0.5, 0.05], [0.5, 0.95]], direction_vec=[1.0, 0.0])

env_nominal = EnvironmentSignal(available=True, stale=False, source="open-meteo", temperature_c=24.0, humidity_pct=50.0, us_aqi=45, weather_code=1, quality=1.0)
env_missing = EnvironmentSignal(available=False, stale=True)

baselines = [
    ("A_Occupancy_Only", ATZRIWeights(wD=0.0, wO=1.0, wM=0.0, wF=0.0, wZ=0.0, wE=0.0, wP=0.0), env_missing),
    ("B_Occ_Plus_Density", ATZRIWeights(wD=0.5, wO=0.5, wM=0.0, wF=0.0, wZ=0.0, wE=0.0, wP=0.0), env_missing),
    ("C_Occ_Plus_Motion_Flow", ATZRIWeights(wD=0.0, wO=0.4, wM=0.3, wF=0.3, wZ=0.0, wE=0.0, wP=0.0), env_missing),
    ("D_Vision_Only_ATZRI", ATZRIWeights(), env_missing),
    ("E_Complete_ATZRI_NominalEnv", ATZRIWeights(), env_nominal),
]

video_eval = []
for vpath, human_label in [
    ("samples/demo_crowd.mp4", "normal_corridor_movement_low_density"),
    ("samples/crossing_test.mp4", "opposing_crossing_low_density_not_emergency"),
]:
    cap = cv2.VideoCapture(vpath)
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok or fr is None:
            break
        frames.append(fr)
    cap.release()

    # Run tracker + analytics once to extract per-frame signals
    an = CrowdAnalyticsEngine()
    mo = PerZoneMotionAnalyzer()
    extracted = []
    for f_idx, fr in enumerate(frames):
        h, w = fr.shape[:2]
        tracks = tracker.detect_and_track(fr)
        tnorm = [(p.track_id, ((p.bbox[0] + p.bbox[2]) * 0.5) / w, p.bbox[3] / h) for p in tracks]
        zm, _ = an.evaluate(tnorm, [z_corridor], [tw_center], now=100.0 + f_idx / 15.0)
        z_m = zm[0]
        mot = mo.analyze(fr, [z_corridor]).get(z_corridor.id)
        extracted.append({
            "occ": z_m.occupancy,
            "dens": z_m.density_sqm,
            "mot": mot.motion_anomaly if mot else 0.0,
            "flow": max(mot.flow_inconsistency if mot else 0.0, 0.55 if z_m.counterflow_detected else 0.0),
        })

    for bname, weights, env in baselines:
        eng = ATZRIEngine(weights=weights)
        scores, levels = [], []
        for ex in extracted:
            az = eng.assess_zone(
                zone_id=z_corridor.id,
                zone_name=z_corridor.name,
                zone_type=z_corridor.zone_type,
                occupancy=ex["occ"],
                max_occupancy=z_corridor.max_occupancy,
                density_sqm=ex["dens"],
                density_limit=z_corridor.density_limit,
                motion_anomaly=ex["mot"],
                flow_inconsistency=ex["flow"],
                reliability=1.0,
                environment=env,
            )
            scores.append(az.score)
            levels.append(az.level)
        video_eval.append({
            "video": vpath,
            "human_label": human_label,
            "frames": len(frames),
            "baseline": bname,
            "mean_score": round(statistics.mean(scores), 2),
            "max_score": max(scores),
            "final_level": levels[-1],
            "false_high_or_crit_frames": sum(1 for lv in levels if lv in ("HIGH", "CRITICAL")),
        })

# --- Stage 9.6: Predictive AI Untouched Test-Split Investigation (N=250, 0..129 train/val, 130..249 untouched test) ---
rng = random.Random(99)
series = []
for t in range(250):
    base = 16.0 + 9.0 * math.sin(2.0 * math.pi * t / 55.0) + (5.0 if 150 <= t <= 185 else 0.0)
    series.append(max(0, int(round(base + rng.gauss(0.0, 1.3)))))

horizon_steps = {1: 2, 3: 5, 5: 8}
peng = PredictiveCongestionEngine()
errs = {h: {"pred": [], "pers": [], "ma5": [], "lin10": [], "cov": 0} for h in (1, 3, 5)}

for t in range(len(series) - 8):
    occ = series[t]
    inflow = max(0, occ - series[t - 1]) if t > 0 else 1
    outflow = max(0, series[t - 1] - occ) if t > 0 else 0
    res = peng.push_and_predict(
        ZoneObservation(zone_id="z-s96", occupancy=occ, capacity=35, density_sqm=occ / 15.0, inflow=inflow, outflow=outflow, avg_speed=0.45, counterflow_ratio=0.1, stationary_accumulation=False),
        horizons_min=(1, 3, 5),
    )
    if t >= 130:  # Untouched test split (112 steps)
        hist10 = series[t - 9 : t + 1]
        xs = list(range(10))
        mx, my = 4.5, sum(hist10) / 10.0
        slope10 = sum((x - mx) * (y - my) for x, y in zip(xs, hist10)) / sum((x - mx) ** 2 for x in xs)
        ma5 = sum(series[t - 4 : t + 1]) / 5.0
        for idx_h, h in enumerate((1, 3, 5)):
            actual = series[t + horizon_steps[h]]
            h_obj = res["horizons"][idx_h]
            errs[h]["pred"].append(float(h_obj["predicted_occupancy"]) - actual)
            errs[h]["pers"].append(occ - actual)
            errs[h]["ma5"].append(ma5 - actual)
            errs[h]["lin10"].append(max(0.0, occ + slope10 * (h * 1.5)) - actual)
            b = h_obj["heuristic_uncertainty_band"]
            if b and b[0] <= actual <= b[1]:
                errs[h]["cov"] += 1

pred_res = {}
for h in (1, 3, 5):
    n_test = len(errs[h]["pred"])
    pred_res[str(h)] = {
        k: {
            "mae": round(statistics.mean([abs(e) for e in v]), 3),
            "rmse": round(math.sqrt(sum(e * e for e in v) / len(v)), 3),
        }
        for k, v in errs[h].items() if k != "cov"
    }
    pred_res[str(h)]["pred_empirical_coverage"] = round(errs[h]["cov"] / n_test, 3)

out = {"atzri_human_labelled_videos": video_eval, "predictive_untouched_test_112_steps": pred_res}
(OUT / "stage9_5_6_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print(json.dumps(out, indent=2))
