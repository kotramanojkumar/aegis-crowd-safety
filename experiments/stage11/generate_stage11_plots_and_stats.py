"""Generate Stage 11 figures (docs/figures/) and Stage 11.5 statistical summary strictly from saved JSONs."""
from __future__ import annotations

import json
import math
import os
import statistics

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np


def iqr(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    q75, q25 = np.percentile(vals, [75, 25])
    return float(q75 - q25)


def ci95_t(vals: list[float]) -> tuple[float, float] | None:
    n = len(vals)
    if n < 2:
        return None
    # Two-sided 95% t critical values for small n
    t_crit_map = {2: 12.706, 3: 4.303, 4: 3.182, 5: 2.776, 6: 2.571, 10: 2.262}
    t_crit = t_crit_map.get(n, 1.96)
    m = statistics.mean(vals)
    sd = statistics.stdev(vals)
    half = t_crit * (sd / math.sqrt(n))
    return (round(m - half, 3), round(m + half, 3))


def make_ablation_plots(abl: dict) -> None:
    rows = abl["summary"]
    cfgs = [r["config"] for r in rows]
    sens = [r["sensitivity"] for r in rows]
    spec = [r["specificity"] for r in rows]
    f1 = [r["f1"] for r in rows]
    fpr = [r["false_high_rate"] for r in rows]

    x = np.arange(len(cfgs))
    w = 0.2
    fig, ax = plt.subplots(figsize=(10, 5.2))
    ax.bar(x - 1.5 * w, sens, w, label="Sensitivity")
    ax.bar(x - 0.5 * w, spec, w, label="Specificity")
    ax.bar(x + 0.5 * w, f1, w, label="F1 Score")
    ax.bar(x + 1.5 * w, fpr, w, label="False HIGH Rate", color="#d62728")
    ax.set_xticks(x)
    ax.set_xticklabels([f"Config {c}" for c in cfgs])
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("Proportion (0–1)")
    ax.set_title("Stage 11.2: ATZRI 7-Configuration Ablation (10 Scenarios, 400 Steps/Config)")
    ax.legend(loc="upper right", ncol=2, frameon=True)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig("docs/figures/stage11_2_atzri_ablation_f1_fpr.png", dpi=160)
    plt.close(fig)

    flips = [r["total_level_flips"] for r in rows]
    delays = [r["mean_detection_delay_steps"] if r["mean_detection_delay_steps"] is not None else 0.0 for r in rows]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.5))
    ax1.bar(cfgs, flips, color="#1f77b4")
    ax1.set_title("Risk-Level Flips (400 Steps)")
    ax1.set_xlabel("Configuration")
    ax1.set_ylabel("Total Level Transitions")
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    ax2.bar(cfgs, delays, color="#ff7f0e")
    ax2.set_title("Mean Hazard Detection Delay (Steps)")
    ax2.set_xlabel("Configuration")
    ax2.set_ylabel("Delay (steps)")
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    fig.suptitle("Stage 11.2: Stability vs. EMA Smoothing Lag Trade-Off (Configs A–G)")
    fig.tight_layout()
    fig.savefig("docs/figures/stage11_2_atzri_stability_delay.png", dpi=160)
    plt.close(fig)


def make_cpu_plots(bench: dict) -> None:
    summ = bench["summary"]
    labels = [s["config"] for s in summ]
    agg_m = [s["agg_fps_mean"] for s in summ]
    agg_sd = [s["agg_fps_sd"] for s in summ]
    cam_m = [s["per_cam_fps_mean"] for s in summ]
    cam_sd = [s["per_cam_fps_sd"] for s in summ]

    x = np.arange(len(labels))
    w = 0.35
    fig, ax = plt.subplots(figsize=(9.5, 5.0))
    ax.bar(x - w / 2, agg_m, w, yerr=agg_sd, capsize=4, label="Aggregate FPS (mean ± SD)")
    ax.bar(x + w / 2, cam_m, w, yerr=cam_sd, capsize=4, label="Per-Camera FPS (mean ± SD)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Throughput (FPS)")
    ax.set_title("Stage 11.4: Multi-Stream CPU Throughput (5 Trials/Config, 5s Window)")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig("docs/figures/stage11_4_cpu_scaling_fps.png", dpi=160)
    plt.close(fig)

    p50 = [s["p50_ms_mean"] for s in summ]
    p95 = [s["p95_ms_mean"] for s in summ]
    p99 = [s["p99_ms_mean"] for s in summ]
    w = 0.25
    fig, ax = plt.subplots(figsize=(9.5, 5.0))
    ax.bar(x - w, p50, w, label="p50 Latency (ms)")
    ax.bar(x, p95, w, label="p95 Latency (ms)")
    ax.bar(x + w, p99, w, label="p99 Latency (ms)")
    ax.set_xticks(x)
    ax.set_xticklabels(labels)
    ax.set_ylabel("Per-Inference Latency (ms)")
    ax.set_title("Stage 11.4: Inference Latency Percentiles Across Stream Concurrency (5 Trials/Config)")
    ax.legend()
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig("docs/figures/stage11_4_cpu_latency_tail.png", dpi=160)
    plt.close(fig)


def compute_stats(bench: dict) -> dict:
    trials = bench["trials"]
    by_cfg: dict[str, list[dict]] = {}
    for t in trials:
        by_cfg.setdefault(t["config"], []).append(t)

    stats_out = {}
    for cfg, grp in by_cfg.items():
        agg = [r["aggregate_fps"] for r in grp]
        cam = [r["per_camera_fps_mean"] for r in grp]
        p95 = [r["latency_p95_ms"] for r in grp]
        stats_out[cfg] = {
            "n_trials": len(grp),
            "agg_fps": {
                "mean": round(statistics.mean(agg), 3),
                "sd": round(statistics.stdev(agg), 3),
                "median": round(statistics.median(agg), 3),
                "iqr": round(iqr(agg), 3),
                "ci95_t": ci95_t(agg),
            },
            "per_cam_fps": {
                "mean": round(statistics.mean(cam), 3),
                "sd": round(statistics.stdev(cam), 3),
                "median": round(statistics.median(cam), 3),
                "iqr": round(iqr(cam), 3),
                "ci95_t": ci95_t(cam),
            },
            "p95_ms": {
                "mean": round(statistics.mean(p95), 2),
                "sd": round(statistics.stdev(p95), 2),
                "median": round(statistics.median(p95), 2),
                "iqr": round(iqr(p95), 2),
                "ci95_t": ci95_t(p95),
            },
        }
    return stats_out


def main() -> None:
    os.makedirs("docs/figures", exist_ok=True)
    abl = json.load(open("experiments/stage11/stage11_2_atzri_ablation.json"))
    bench = json.load(open("experiments/stage11/stage11_4_cpu_benchmarks.json"))

    make_ablation_plots(abl)
    make_cpu_plots(bench)
    stats_out = compute_stats(bench)
    with open("experiments/stage11/stage11_5_stats.json", "w") as f:
        json.dump(stats_out, f, indent=2)
    print(json.dumps(stats_out, indent=2))


if __name__ == "__main__":
    main()
