"""Research Experiment Script: Baselines A/B/C vs ATZRI + Ablation Studies."""
from __future__ import annotations

import time
from vision.atzri import ATZRIEngine, ATZRIWeights


def _simulate_sequence(weights: ATZRIWeights, ema_alpha: float = 0.35) -> dict:
    engine = ATZRIEngine(weights=weights, ema_alpha=ema_alpha, window_size=10)
    # 30-step synthetic scenario:
    # Steps 0..9: normal (occ=3, motion=0.1, flow=0.1, normal zone)
    # Steps 10..19: escalating hazard (occ=18/20, density=3.2/3.5, motion=0.8, flow=0.7, restricted)
    # Steps 20..24: transient 1-frame detector dropout (occ=0, reliability=0.1)
    # Steps 25..29: recovery (occ=4/20, motion=0.1, normal)
    scores = []
    levels = []
    t0 = time.perf_counter()
    for step in range(30):
        if step < 10:
            occ, dens, mot, flw, zt, rel = 3, 0.5, 0.1, 0.1, "normal", 1.0
        elif step < 20:
            occ, dens, mot, flw, zt, rel = 18, 3.2, 0.8, 0.7, "restricted", 1.0
        elif step < 25:
            occ, dens, mot, flw, zt, rel = 0, 0.0, 0.0, 0.0, "restricted", 0.1
        else:
            occ, dens, mot, flw, zt, rel = 4, 0.6, 0.1, 0.1, "normal", 1.0

        res = engine.assess_zone(
            zone_id="exp-z1",
            zone_name="Gate A",
            zone_type=zt,
            occupancy=occ,
            max_occupancy=20,
            density_sqm=dens,
            density_limit=3.5,
            motion_anomaly=mot,
            flow_inconsistency=flw,
            reliability=rel,
        )
        scores.append(res.score)
        levels.append(res.level)

    latency_ms = (time.perf_counter() - t0) * 1000.0 / 30.0
    # Measure alert stability (number of level transitions) & dropout resilience (score at step 22)
    transitions = sum(1 for i in range(1, len(levels)) if levels[i] != levels[i - 1])
    peak_hazard = max(scores[10:20])
    dropout_score = scores[22]
    return {
        "peak_hazard_score": round(peak_hazard, 1),
        "dropout_retention_score": round(dropout_score, 1),
        "level_transitions": transitions,
        "latency_ms_per_step": round(latency_ms, 4),
    }


def main() -> None:
    configs = {
        "Full ATZRI": (ATZRIWeights(), 0.35),
        "Ablation: No Temporal Persistence (wP=0)": (ATZRIWeights(wP=0.0), 0.35),
        "Ablation: No Motion Analysis (wM=0,wF=0)": (ATZRIWeights(wM=0.0, wF=0.0), 0.35),
        "Ablation: No Zone Violation (wZ=0)": (ATZRIWeights(wZ=0.0), 0.35),
        "Ablation: No Density (wD=0)": (ATZRIWeights(wD=0.0), 0.35),
        "Baseline B/C: Unsmoothed (alpha=1.0)": (ATZRIWeights(), 1.0),
    }
    print("Variant | Peak Hazard | Dropout Retention | Level Transitions | Latency (ms/step)")
    print("--- | --- | --- | --- | ---")
    for name, (w, alpha) in configs.items():
        r = _simulate_sequence(w, ema_alpha=alpha)
        print(f"{name} | {r['peak_hazard_score']} | {r['dropout_retention_score']} | {r['level_transitions']} | {r['latency_ms_per_step']}")


if __name__ == "__main__":
    main()
