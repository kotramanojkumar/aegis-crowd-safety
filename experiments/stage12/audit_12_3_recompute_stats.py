"""Stage 12.3 — Independent Recomputation of Stage 11.2 and Stage 11.4 Statistics from Raw CSV/JSON."""
from __future__ import annotations

import csv
import json
import math
import statistics


def recompute_stage11_2() -> dict:
    raw = json.load(open("experiments/stage11/stage11_2_atzri_ablation.json"))
    by_cfg = {}
    for row in raw["per_scenario"]:
        by_cfg.setdefault(row["config"], []).append(row)

    out = {}
    for cid, rows in by_cfg.items():
        tp = sum(r["tp"] for r in rows)
        fp = sum(r["fp"] for r in rows)
        tn = sum(r["tn"] for r in rows)
        fn = sum(r["fn"] for r in rows)
        sens = tp / (tp + fn)
        spec = tn / (tn + fp)
        prec = tp / (tp + fp)
        f1 = 2 * prec * sens / (prec + sens)
        fpr = fp / (fp + tn)
        delays = [r["delay_steps"] for r in rows if r["delay_steps"] is not None]
        # Scenario-level grouped metrics (unit = 1 scenario, N=10: 6 positive, 4 negative)
        scen_tp = sum(1 for r in rows if r["detected_hazard"] is True)
        scen_fn = sum(1 for r in rows if r["detected_hazard"] is False)
        scen_fp = sum(1 for r in rows if r["detected_hazard"] is None and r["fp"] > 0)
        scen_tn = sum(1 for r in rows if r["detected_hazard"] is None and r["fp"] == 0)
        out[cid] = {
            "step_level": {
                "tp": tp, "fp": fp, "tn": tn, "fn": fn,
                "sensitivity": round(sens, 4), "specificity": round(spec, 4),
                "precision": round(prec, 4), "f1": round(f1, 4),
                "false_high_rate": round(fpr, 4),
                "mean_delay_steps": round(sum(delays) / len(delays), 2) if delays else None,
            },
            "scenario_level_n10": {
                "scen_tp": scen_tp, "scen_fn": scen_fn, "scen_fp": scen_fp, "scen_tn": scen_tn,
                "scen_recall": round(scen_tp / 6.0, 4),
                "scen_specificity": round(scen_tn / 4.0, 4),
            },
        }
    return out


def recompute_stage11_4() -> dict:
    with open("experiments/stage11/stage11_4_cpu_benchmarks_trials.csv", newline="") as f:
        rows = list(csv.DictReader(f))

    by_cfg = {}
    for r in rows:
        by_cfg.setdefault(r["config"], []).append(r)

    t_crit_df4 = 2.776445
    out = {}
    for cfg, grp in by_cfg.items():
        agg = [float(r["aggregate_fps"]) for r in grp]
        cam = [float(r["per_camera_fps_mean"]) for r in grp]
        p50 = [float(r["latency_p50_ms"]) for r in grp]
        p95 = [float(r["latency_p95_ms"]) for r in grp]
        p99 = [float(r["latency_p99_ms"]) for r in grp]
        rss = [float(r["peak_rss_mb"]) for r in grp]
        timeouts = sum(int(r["scheduler_timeouts"]) for r in grp)
        drops = sum(int(r["queue_overflow_drops"]) for r in grp)
        starved = sum(int(r["starved_cameras"]) for r in grp)

        m_agg = statistics.mean(agg)
        sd_agg = statistics.stdev(agg)
        ci_half = t_crit_df4 * sd_agg / math.sqrt(len(agg))
        out[cfg] = {
            "n_trials": len(grp),
            "agg_fps_mean": round(m_agg, 3),
            "agg_fps_sd": round(sd_agg, 3),
            "agg_fps_median": round(statistics.median(agg), 3),
            "agg_fps_ci95_t": [round(m_agg - ci_half, 3), round(m_agg + ci_half, 3)],
            "per_cam_fps_mean": round(statistics.mean(cam), 3),
            "p50_ms_mean": round(statistics.mean(p50), 2),
            "p95_ms_mean": round(statistics.mean(p95), 2),
            "p99_ms_mean": round(statistics.mean(p99), 2),
            "peak_rss_mb_max": round(max(rss), 2),
            "timeouts": timeouts, "drops": drops, "starved": starved,
        }

    # Welch t-statistic for pytorch_n1 vs onnx_n1 aggregate FPS
    a = [float(r["aggregate_fps"]) for r in by_cfg["pytorch_n1"]]
    b = [float(r["aggregate_fps"]) for r in by_cfg["onnx_n1"]]
    va, vb = statistics.variance(a), statistics.variance(b)
    se = math.sqrt(va / len(a) + vb / len(b))
    t_welch = (statistics.mean(a) - statistics.mean(b)) / se
    df_welch = ((va / len(a) + vb / len(b)) ** 2) / (((va / len(a)) ** 2) / (len(a) - 1) + ((vb / len(b)) ** 2) / (len(b) - 1))
    out["welch_pytorch_n1_vs_onnx_n1"] = {
        "speedup_ratio": round(statistics.mean(a) / statistics.mean(b), 2),
        "t_stat": round(t_welch, 3),
        "df_welch": round(df_welch, 2),
    }
    return out


def main() -> None:
    res = {"stage11_2_recomputed": recompute_stage11_2(), "stage11_4_recomputed": recompute_stage11_4()}
    with open("experiments/stage12/stage12_3_recomputed_stats.json", "w") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
