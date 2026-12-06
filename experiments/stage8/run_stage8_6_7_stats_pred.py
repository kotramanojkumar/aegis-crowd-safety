import csv
import json
import math
import random
import statistics
import time
from pathlib import Path
import numpy as np
import psutil

from vision.pipeline import CameraStreamWorker, PersonTracker
from vision.predictive_ai import PredictiveCongestionEngine, ZoneObservation

OUT = Path("experiments/stage8")
OUT.mkdir(parents=True, exist_ok=True)

# --- Stage 8.6: Expanded 200-step Chronological Predictive Evaluation (1, 3, 5 min horizons) ---
rng = random.Random(42)
series = []
for t in range(200):
    # Multi-regime deterministic + bounded noise series (no leakage)
    base = 14.0 + 10.0 * math.sin(2.0 * math.pi * t / 60.0) + (6.0 if 75 <= t <= 110 else 0.0)
    val = max(0, int(round(base + rng.gauss(0.0, 1.2))))
    series.append(val)

# Horizon step mappings in PredictiveCongestionEngine: step_mult = h * 1.5 -> h=1->2, h=3->5, h=5->8 steps
horizon_steps = {1: 2, 3: 5, 5: 8}
pred_eng = PredictiveCongestionEngine()

metrics_by_h = {
    h: {"pred": [], "pers": [], "ma5": [], "lin": [], "covered": 0, "widths": [], "pred_series": []}
    for h in (1, 3, 5)
}

for t in range(len(series) - 8):
    occ = series[t]
    inflow = max(0, occ - series[t - 1]) if t > 0 else 1
    outflow = max(0, series[t - 1] - occ) if t > 0 else 0
    obs = ZoneObservation(
        zone_id="z-s86",
        occupancy=occ,
        capacity=35,
        density_sqm=occ / 15.0,
        inflow=inflow,
        outflow=outflow,
        avg_speed=0.45,
        counterflow_ratio=0.1,
        stationary_accumulation=False,
    )
    res = pred_eng.push_and_predict(obs, horizons_min=(1, 3, 5))
    if t >= 40:  # 40-step chronological warmup -> 152 held-out evaluation steps
        hist10 = series[t - 9 : t + 1]
        xs = list(range(10))
        mx, my = 4.5, sum(hist10) / 10.0
        slope10 = sum((x - mx) * (y - my) for x, y in zip(xs, hist10)) / sum((x - mx) ** 2 for x in xs)
        ma5 = sum(series[t - 4 : t + 1]) / 5.0

        for idx_h, h in enumerate((1, 3, 5)):
            step_ahead = horizon_steps[h]
            actual = series[t + step_ahead]
            h_obj = res["horizons"][idx_h]
            p_eng = float(h_obj["predicted_occupancy"])
            band = h_obj["heuristic_uncertainty_band"]
            p_lin = max(0.0, occ + slope10 * (h * 1.5))

            metrics_by_h[h]["pred"].append(p_eng - actual)
            metrics_by_h[h]["pers"].append(occ - actual)
            metrics_by_h[h]["ma5"].append(ma5 - actual)
            metrics_by_h[h]["lin"].append(p_lin - actual)
            metrics_by_h[h]["pred_series"].append(p_eng)
            if band:
                metrics_by_h[h]["widths"].append(band[1] - band[0])
                if band[0] <= actual <= band[1]:
                    metrics_by_h[h]["covered"] += 1


def summarize_errs(errs: list[float]) -> dict:
    abs_e = [abs(e) for e in errs]
    return {
        "mae": round(statistics.mean(abs_e), 3),
        "rmse": round(math.sqrt(sum(e * e for e in errs) / len(errs)), 3),
        "bias": round(statistics.mean(errs), 3),
    }


pred_summary = {"series_len": len(series), "warmup_steps": 40, "held_out_steps": len(metrics_by_h[1]["pred"]), "horizons": {}}
for h, d in metrics_by_h.items():
    diffs = [abs(d["pred_series"][i] - d["pred_series"][i - 1]) for i in range(1, len(d["pred_series"]))]
    pred_summary["horizons"][str(h)] = {
        "predictive_engine": {
            **summarize_errs(d["pred"]),
            "forecast_stability_mean_abs_step_delta": round(statistics.mean(diffs), 3),
            "empirical_coverage": round(d["covered"] / len(d["pred"]), 3),
            "mean_band_width": round(statistics.mean(d["widths"]), 2),
        },
        "persistence": summarize_errs(d["pers"]),
        "moving_avg_5": summarize_errs(d["ma5"]),
        "linear_trend_10": summarize_errs(d["lin"]),
    }

# --- Stage 8.7: 5-Trial Statistical Reliability (N=1, 2, 4, 5.0s each) ---
warm = PersonTracker(model_path="models/person-detector.pt")
warm.detect_and_track(np.zeros((360, 640, 3), dtype=np.uint8))

stat_rows = []
for n in (1, 2, 4):
    for trial in range(1, 6):
        psutil.cpu_percent(interval=None)
        workers = [CameraStreamWorker(f"st8-{n}-{trial}-{i}", "file", "samples/demo_crowd.mp4", "models/person-detector.pt") for i in range(n)]
        for w in workers:
            w.start()
        cpus = []
        t0 = time.perf_counter()
        while time.perf_counter() - t0 < 5.0:
            time.sleep(0.5)
            cpus.append(psutil.cpu_percent(interval=None))
        agg_fps = round(sum(w.metrics.fps for w in workers), 2)
        p95s = [w.metrics.p95_inference_ms for w in workers if w.metrics.p95_inference_ms > 0]
        p95_mean = round(statistics.mean(p95s), 2) if p95s else 0.0
        drops = sum(w.metrics.dropped_frames for w in workers)
        skips = sum(w.metrics.adaptive_skipped_frames for w in workers)
        for w in workers:
            w.stop()
        stat_rows.append({
            "streams": n,
            "trial": trial,
            "agg_fps": agg_fps,
            "p95_ms": p95_mean,
            "cpu_pct": round(statistics.mean(cpus), 1),
            "drops": drops,
            "skips": skips,
        })
        time.sleep(0.3)

stat_summary = {}
for n in (1, 2, 4):
    sub = [r for r in stat_rows if r["streams"] == n]
    fps_vals = sorted(r["agg_fps"] for r in sub)
    p95_vals = sorted(r["p95_ms"] for r in sub)
    stat_summary[f"N={n}"] = {
        "n_trials": len(sub),
        "agg_fps_mean": round(statistics.mean(fps_vals), 2),
        "agg_fps_std": round(statistics.stdev(fps_vals), 2),
        "agg_fps_median": round(statistics.median(fps_vals), 2),
        "agg_fps_iqr": round(fps_vals[3] - fps_vals[1], 2),
        "p95_ms_mean": round(statistics.mean(p95_vals), 2),
        "p95_ms_std": round(statistics.stdev(p95_vals), 2),
        "total_drops_all_trials": sum(r["drops"] for r in sub),
    }

(OUT / "stage8_6_7_results.json").write_text(json.dumps({"predictive": pred_summary, "stat_trials": stat_rows, "stat_summary": stat_summary}, indent=2), encoding="utf-8")
with open(OUT / "stage8_7_trials.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(stat_rows[0].keys()))
    w.writeheader()
    w.writerows(stat_rows)
print("PREDICTIVE_152_STEPS:", json.dumps(pred_summary, indent=2))
print("STAT_5_TRIALS:", json.dumps(stat_summary, indent=2))
