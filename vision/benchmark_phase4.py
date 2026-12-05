"""Phase 4.9 & 4.10: Reproducible evaluation & hardware benchmarking across 6 crowd risk strategies (A-F)."""
from __future__ import annotations

import json
import os
import platform
import time
from pathlib import Path

from vision.predictive_ai import (
    CrowdAnomalyDetector,
    PredictiveCongestionEngine,
    ZoneObservation,
    compute_adaptive_atzri_v2,
)


def _generate_controlled_scenarios() -> list[tuple[ZoneObservation, int]]:
    """Controlled deterministic evaluation sequence (normal -> rising congestion -> counterflow -> degraded calm).
    Labels (0=safe, 1=emerging_congestion_or_risk) are strictly from the synthetic scenario ground truth.
    """
    seq: list[tuple[ZoneObservation, int]] = []
    # 12 normal baseline steps
    for i in range(12):
        seq.append((ZoneObservation("bench-z1", 12 + (i % 3), 50, 0.5, 2, 2, 1.1, 0.05, False, 0.1, 1.0, 20.0, 85.0, 0, "online"), 0))
    # 10 rising congestion + bottleneck steps (label=1)
    for i in range(10):
        occ = 32 + i * 2
        seq.append((ZoneObservation("bench-z1", occ, 50, occ / 25.0, 6, 1, 0.2, 0.35, True, 0.4, 1.0, 19.0, 82.0, 0, "online"), 1))
    # 6 low-quality/noisy camera steps during normal occupancy (label=0, tests false-positive suppression)
    for i in range(6):
        seq.append((ZoneObservation("bench-z1", 15, 50, 0.6, 2, 2, 0.9, 0.42, False, 0.0, 0.4, 4.0, 25.0, 15, "degraded"), 0))
    return seq


def _metrics(preds: list[int], labels: list[int]) -> dict:
    tp = sum(1 for p, y in zip(preds, labels) if p == 1 and y == 1)
    fp = sum(1 for p, y in zip(preds, labels) if p == 1 and y == 0)
    fn = sum(1 for p, y in zip(preds, labels) if p == 0 and y == 1)
    tn = sum(1 for p, y in zip(preds, labels) if p == 0 and y == 0)
    prec = tp / (tp + fp) if (tp + fp) else 0.0
    rec = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) else 0.0
    fpr = fp / (fp + tn) if (fp + tn) else 0.0
    return {
        "precision": round(prec, 3),
        "recall": round(rec, 3),
        "f1": round(f1, 3),
        "false_positive_rate": round(fpr, 3),
    }


def run_benchmark(output_path: Path | None = None) -> dict:
    scenarios = _generate_controlled_scenarios()
    labels = [y for _, y in scenarios]

    predictor = PredictiveCongestionEngine()
    detector = CrowdAnomalyDetector()

    strategies: dict[str, list[int]] = {
        "A_baseline_threshold": [],
        "B_density_only": [],
        "C_flow_only": [],
        "D_multi_signal": [],
        "E_adaptive_multi_signal": [],
        "F_confidence_aware_adaptive": [],
    }
    latencies_ms: list[float] = []

    for obs, _ in scenarios:
        t0 = time.perf_counter()
        pred = predictor.push_and_predict(obs)
        anom = detector.evaluate(obs)
        c_prob = pred["horizons"][-1]["congestion_probability"]
        base_score = min(100.0, (obs.occupancy / obs.capacity) * 65.0 + obs.counterflow_ratio * 40.0 + (15.0 if obs.stationary_accumulation else 0.0))
        cam_q = 0.35 if obs.camera_status == "degraded" else 0.95
        v2 = compute_adaptive_atzri_v2(base_score, {}, anom["anomaly_score"], c_prob, obs.camera_status, cam_q, "fresh")
        latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        strategies["A_baseline_threshold"].append(1 if obs.occupancy >= int(0.8 * obs.capacity) else 0)
        strategies["B_density_only"].append(1 if obs.density_sqm >= 1.2 else 0)
        strategies["C_flow_only"].append(1 if obs.counterflow_ratio >= 0.30 else 0)
        strategies["D_multi_signal"].append(1 if base_score >= 55.0 else 0)
        strategies["E_adaptive_multi_signal"].append(1 if v2["score"] >= 55.0 else 0)
        strategies["F_confidence_aware_adaptive"].append(1 if (v2["score"] >= 55.0 and v2["confidence"] >= 0.5) else 0)

    sorted_lat = sorted(latencies_ms)
    mean_lat = sum(latencies_ms) / len(latencies_ms)
    p95_lat = sorted_lat[min(len(sorted_lat) - 1, int(0.95 * len(sorted_lat)))]

    ram_mb = 0.0
    try:
        import psutil
        ram_mb = round(psutil.Process(os.getpid()).memory_info().rss / (1024 * 1024), 1)
    except Exception:
        pass

    report = {
        "benchmark_version": "4.0",
        "scenario_type": "controlled_synthetic_sequence",
        "samples_evaluated": len(scenarios),
        "hardware": {
            "platform": platform.platform(),
            "processor": platform.processor(),
        },
        "performance": {
            "mean_pipeline_ms": round(mean_lat, 3),
            "p95_pipeline_ms": round(p95_lat, 3),
            "process_ram_mb": ram_mb,
        },
        "ablation_results": {k: _metrics(v, labels) for k, v in strategies.items()},
    }
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "docs" / "phase4_benchmark_results.json"
    res = run_benchmark(out)
    print(json.dumps(res, indent=2))
