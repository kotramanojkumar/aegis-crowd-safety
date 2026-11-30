"""Phase 4 Reproducible Evaluation & Ablation Harness (SIMULATED streams only).

All metrics produced by this module are derived from deterministic synthetic
pedestrian streams (``is_simulated=True``). Real bathing-ghat field accuracy
is explicitly ``NOT VERIFIED``.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict
import json
import math
import random
from typing import Any

from edge.fusion.hybrid_estimator import HybridOccupancyEstimator
from edge.fusion.regime_switcher import RegimeAdaptiveController

DURATIONS: dict[str, int] = {
    "short": 60,
    "medium": 300,
    "long": 900,
}

SPARSE_COMPUTE_UNITS = 1.0
DENSE_COMPUTE_UNITS = 4.0


def _compute_series_metrics(
    truth: list[float],
    estimates: list[float],
    ci_lows: list[float],
    ci_highs: list[float],
) -> dict[str, float]:
    n = len(truth)
    if n == 0:
        return {"mae": 0.0, "rmse": 0.0, "final_drift": 0.0, "ci_95_coverage": 0.0}

    abs_errors = [abs(est - gt) for est, gt in zip(estimates, truth)]
    sq_errors = [(est - gt) ** 2 for est, gt in zip(estimates, truth)]
    covered = sum(
        1 for gt, lo, hi in zip(truth, ci_lows, ci_highs) if lo <= gt <= hi
    )
    return {
        "mae": round(sum(abs_errors) / n, 4),
        "rmse": round(math.sqrt(sum(sq_errors) / n), 4),
        "final_drift": round(abs(estimates[-1] - truth[-1]), 4),
        "ci_95_coverage": round(covered / n, 4),
    }


def _simulate_pedestrian_stream(
    steps: int,
    rng: random.Random,
    *,
    initial_occupancy: float = 25.0,
    snapshot_interval: int = 10,
    density_sigma: float = 2.0,
) -> list[dict[str, Any]]:
    """Generate a deterministic synthetic pedestrian flow & observation stream."""
    occ = float(initial_occupancy)
    stream: list[dict[str, Any]] = []

    for t in range(1, steps + 1):
        # Smoothly varying arrival/departure rates simulating crowd ebb & surge
        wave = math.sin(2.0 * math.pi * t / 180.0)
        mean_in = max(0.5, 2.2 + 1.4 * wave)
        mean_out = max(0.5, 2.0 - 1.1 * wave)

        true_in = sum(1 for _ in range(6) if rng.random() < (mean_in / 6.0))
        true_out = sum(1 for _ in range(6) if rng.random() < (mean_out / 6.0))
        true_out = min(true_out, int(occ + true_in))
        occ = max(0.0, occ + true_in - true_out)

        # Noisy tripwire with asymmetric miss bias (misses ~7% of departures, ~2% of arrivals)
        obs_in = sum(1 for _ in range(true_in) if rng.random() > 0.02)
        obs_out = sum(1 for _ in range(true_out) if rng.random() > 0.07)

        snapshot: float | None = None
        if t % snapshot_interval == 0:
            snapshot = max(0.0, occ + rng.gauss(0.0, density_sigma))

        stream.append(
            {
                "step": t,
                "timestamp_ns": t * 1_000_000_000,
                "true_occupancy": occ,
                "obs_in": obs_in,
                "obs_out": obs_out,
                "density_snapshot": snapshot,
            }
        )

    return stream


def run_ablation_1_occupancy_drift(seed: int = 42) -> dict[str, Any]:
    """Compare tracking_only, density_only, and hybrid_kalman across 60/300/900 steps."""
    initial_occ = 25.0
    density_sigma = 2.0
    snapshot_interval = 10
    results_by_duration: dict[str, Any] = {}

    for label, steps in DURATIONS.items():
        rng = random.Random(seed + steps)
        stream = _simulate_pedestrian_stream(
            steps,
            rng,
            initial_occupancy=initial_occ,
            snapshot_interval=snapshot_interval,
            density_sigma=density_sigma,
        )

        truth: list[float] = []

        # 1) tracking_only
        trk_x = initial_occ
        trk_var = 1.0
        trk_est: list[float] = []
        trk_lo: list[float] = []
        trk_hi: list[float] = []

        # 2) density_only (zero-order hold between periodic snapshots)
        den_x = initial_occ
        den_est: list[float] = []
        den_lo: list[float] = []
        den_hi: list[float] = []

        # 3) hybrid_kalman
        kalman = HybridOccupancyEstimator(
            initial_estimate=initial_occ,
            initial_variance=1.0,
            process_noise_q=0.5,
            measurement_noise_r=density_sigma**2,
        )
        hyb_est: list[float] = []
        hyb_lo: list[float] = []
        hyb_hi: list[float] = []

        for row in stream:
            gt = float(row["true_occupancy"])
            obs_in = int(row["obs_in"])
            obs_out = int(row["obs_out"])
            snap = row["density_snapshot"]
            ts_ns = int(row["timestamp_ns"])

            truth.append(gt)

            # tracking_only update
            trk_x = max(0.0, trk_x + (obs_in - obs_out))
            trk_var += 0.5
            trk_margin = 1.96 * math.sqrt(trk_var)
            trk_est.append(trk_x)
            trk_lo.append(max(0.0, trk_x - trk_margin))
            trk_hi.append(trk_x + trk_margin)

            # density_only update
            if snap is not None:
                den_x = float(snap)
            den_margin = 1.96 * density_sigma
            den_est.append(den_x)
            den_lo.append(max(0.0, den_x - den_margin))
            den_hi.append(den_x + den_margin)

            # hybrid_kalman update
            res = kalman.step(
                in_delta=obs_in,
                out_delta=obs_out,
                density_snapshot=snap,
                timestamp_ns=ts_ns,
            )
            hyb_est.append(res.estimate)
            hyb_lo.append(res.uncertainty_low)
            hyb_hi.append(res.uncertainty_high)

        results_by_duration[label] = {
            "steps": steps,
            "is_simulated": True,
            "tracking_only": _compute_series_metrics(truth, trk_est, trk_lo, trk_hi),
            "density_only": _compute_series_metrics(truth, den_est, den_lo, den_hi),
            "hybrid_kalman": _compute_series_metrics(truth, hyb_est, hyb_lo, hyb_hi),
        }

    return {
        "is_simulated": True,
        "snapshot_interval_steps": snapshot_interval,
        "durations": results_by_duration,
    }


def run_ablation_2_regime_switching(seed: int = 42) -> dict[str, Any]:
    """Compare fixed_dense vs adaptive_regime over a sparse->dense->sparse workload."""
    rng = random.Random(seed + 1000)

    # 300-frame workload: 100 sparse -> 100 dense surge -> 100 sparse
    workload_densities: list[float] = []
    for i in range(300):
        if i < 100:
            base = 0.22 + 0.05 * math.sin(i / 12.0)
        elif i < 200:
            base = 0.92 + 0.18 * math.sin((i - 100) / 10.0)
        else:
            base = 0.24 + 0.05 * math.sin((i - 200) / 12.0)
        workload_densities.append(max(0.02, base + rng.gauss(0.0, 0.03)))

    controller = RegimeAdaptiveController(
        theta_high=0.72,
        theta_low=0.43,
        frame_budget_ms=100.0,
        window_up=3,
        window_down=5,
        initial_regime="SPARSE",
    )

    sparse_frames = 0
    dense_frames = 0
    adaptive_compute = 0.0
    fixed_dense_compute = len(workload_densities) * DENSE_COMPUTE_UNITS

    for idx, density in enumerate(workload_densities):
        simulated_ms = 35.0 if controller.current_regime == "SPARSE" else 82.0
        regime = controller.update(
            density,
            inference_ms=simulated_ms,
            timestamp_ns=(idx + 1) * 1_000_000_000,
        )
        if regime == "SPARSE":
            sparse_frames += 1
            adaptive_compute += SPARSE_COMPUTE_UNITS
        else:
            dense_frames += 1
            adaptive_compute += DENSE_COMPUTE_UNITS

    saved = fixed_dense_compute - adaptive_compute
    savings_pct = (saved / fixed_dense_compute * 100.0) if fixed_dense_compute > 0 else 0.0

    return {
        "is_simulated": True,
        "total_frames": len(workload_densities),
        "fixed_dense": {
            "dense_frames": len(workload_densities),
            "sparse_frames": 0,
            "compute_units": round(fixed_dense_compute, 2),
        },
        "adaptive_regime": {
            "sparse_frames": sparse_frames,
            "dense_frames": dense_frames,
            "compute_units": round(adaptive_compute, 2),
            "compute_units_saved": round(saved, 2),
            "compute_savings_pct": round(savings_pct, 2),
            "transition_count": len(controller.transition_history),
            "transitions": [asdict(t) for t in controller.transition_history],
        },
    }


def run_phase4_ablations(seed: int = 42) -> dict[str, Any]:
    """Run all Phase 4 deterministic ablations on simulated streams."""
    return {
        "is_simulated": True,
        "real_field_accuracy_status": "NOT VERIFIED",
        "field_verification_note": (
            "All evaluations use synthetic/simulated pedestrian streams (is_simulated=True). "
            "Real bathing-ghat field accuracy is NOT VERIFIED."
        ),
        "seed": seed,
        "ablation_1_occupancy_drift": run_ablation_1_occupancy_drift(seed=seed),
        "ablation_2_regime_switching": run_ablation_2_regime_switching(seed=seed),
    }


def format_markdown_summary(report: dict[str, Any]) -> str:
    """Format a Phase 4 ablation report as Markdown."""
    lines: list[str] = [
        "# Phase 4 Evaluation & Ablation Summary",
        "",
        f"- **Simulated Data (`is_simulated`)**: `{report['is_simulated']}`",
        f"- **Real Bathing-Ghat Field Accuracy**: `{report['real_field_accuracy_status']}`",
        f"- **Seed**: `{report['seed']}`",
        "",
        "## Ablation 1: Occupancy Drift & Estimation (Simulated)",
        "",
        "| Duration | Method | MAE | RMSE | Final Drift | 95% CI Coverage |",
        "| :--- | :--- | ---: | ---: | ---: | ---: |",
    ]

    durations = report["ablation_1_occupancy_drift"]["durations"]
    for dur_name in ("short", "medium", "long"):
        d = durations[dur_name]
        steps = d["steps"]
        for method in ("tracking_only", "density_only", "hybrid_kalman"):
            m = d[method]
            lines.append(
                f"| {dur_name} ({steps}) | `{method}` | {m['mae']:.4f} | "
                f"{m['rmse']:.4f} | {m['final_drift']:.4f} | {m['ci_95_coverage']:.2%} |"
            )

    ab2 = report["ablation_2_regime_switching"]
    fd = ab2["fixed_dense"]
    ar = ab2["adaptive_regime"]
    lines.extend(
        [
            "",
            "## Ablation 2: Regime Switching (Simulated Sparse -> Dense -> Sparse)",
            "",
            f"- **Total Frames**: `{ab2['total_frames']}`",
            f"- **Fixed Dense Compute Units**: `{fd['compute_units']}`",
            f"- **Adaptive Regime Compute Units**: `{ar['compute_units']}` "
            f"(`{ar['sparse_frames']}` SPARSE, `{ar['dense_frames']}` DENSE)",
            f"- **Simulated Compute Savings**: `{ar['compute_units_saved']}` units "
            f"(`{ar['compute_savings_pct']}%`)",
            f"- **Regime Transitions**: `{ar['transition_count']}`",
            "",
            "> **Notice**: `is_simulated=True`. Real bathing-ghat field accuracy is **NOT VERIFIED**.",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run Phase 4 reproducible simulated ablations for Aegis Crowd Safety."
    )
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed.")
    parser.add_argument(
        "--format",
        choices=("json", "markdown", "both"),
        default="both",
        help="Output format.",
    )
    args = parser.parse_args(argv)

    report = run_phase4_ablations(seed=args.seed)
    if args.format in ("json", "both"):
        print(json.dumps(report, indent=2))
    if args.format in ("markdown", "both"):
        if args.format == "both":
            print()
        print(format_markdown_summary(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
