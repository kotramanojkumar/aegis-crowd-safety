"""Counting & latency benchmark for CrowdAnalyticsEngine on deterministic ground-truth trajectories."""
from __future__ import annotations

import math
import time

from vision.analytics import CrowdAnalyticsEngine, TripwireConfig, ZoneConfig


def run_benchmark() -> None:
    engine = CrowdAnalyticsEngine()
    zone = ZoneConfig(
        id="bench-z1",
        name="Bench Zone",
        zone_type="normal",
        polygon_norm=[[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]],
        area_sqm=50.0,
        max_occupancy=100,
        density_limit=3.5,
        dwell_limit_sec=60,
        is_calibrated=True,
    )
    tw = TripwireConfig(id="bench-tw1", name="Bench Gate", line_norm=[[0.0, 0.5], [1.0, 0.5]], direction_vec=[0.0, -1.0])

    # Ground truth: 20 tracks enter (y: 0.7 -> 0.3), 10 tracks exit (y: 0.3 -> 0.7)
    gt_entries, gt_exits = 20, 10
    t0 = time.perf_counter()
    frames = 0
    for step in range(30):
        tracks = []
        ts = float(step)
        for i in range(gt_entries):
            y = 0.7 - (step / 29.0) * 0.4
            tracks.append((i + 1, 0.2 + (i % 10) * 0.06, y))
        for j in range(gt_exits):
            y = 0.3 + (step / 29.0) * 0.4
            tracks.append((100 + j, 0.2 + (j % 10) * 0.06, y))
        _, tm = engine.evaluate(tracks, [zone], [tw], now=ts)
        frames += 1

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    pred_entries = tm[0].entries
    pred_exits = tm[0].exits
    err_in = abs(pred_entries - gt_entries)
    err_out = abs(pred_exits - gt_exits)
    mae = (err_in + err_out) / 2.0
    rmse = math.sqrt((err_in ** 2 + err_out ** 2) / 2.0)

    print(f"Frames evaluated: {frames}")
    print(f"Analytics latency: {elapsed_ms / frames:.4f} ms/frame")
    print(f"Ground truth: IN={gt_entries}, OUT={gt_exits}")
    print(f"Predicted:    IN={pred_entries}, OUT={pred_exits}")
    print(f"Counting MAE={mae:.3f}, RMSE={rmse:.3f}")


if __name__ == "__main__":
    run_benchmark()
