"""Stage 11.4 — Controlled 5-Trial Multi-Stream CPU Benchmark.

Evaluates PyTorch (N=1, 2, 4, 6 streams) and ONNX Runtime (N=1 stream) across 5 independent trials each,
using AdaptiveCameraScheduler, PersonTracker, PerZoneMotionAnalyzer, and ATZRIEngine on RAM-preloaded
frames from samples/demo_crowd.mp4 (zero disk writes).
"""
from __future__ import annotations

import csv
import json
import math
import os
import statistics
import sys
import threading
import time

import cv2
import psutil

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from vision.analytics import ZoneConfig
from vision.atzri import ATZRIEngine, EnvironmentSignal
from vision.motion import PerZoneMotionAnalyzer
from vision.pipeline import PersonTracker
from vision.scheduler import AdaptiveCameraScheduler


def load_ram_frames(path: str = "samples/demo_crowd.mp4") -> list:
    cap = cv2.VideoCapture(path)
    frames = []
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    if not frames:
        raise RuntimeError(f"No frames loaded from {path}")
    return frames


def percentile(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = min(len(sorted_vals) - 1, max(0, int(math.ceil(p * len(sorted_vals)) - 1)))
    return sorted_vals[idx]


def run_single_trial(
    frames: list,
    *,
    num_streams: int,
    backend: str,
    trial_idx: int,
    warmup_sec: float = 1.0,
    measure_sec: float = 5.0,
) -> dict:
    scheduler = AdaptiveCameraScheduler(max_concurrent=4)
    proc = psutil.Process(os.getpid())
    zone = ZoneConfig(
        id="bench_zone",
        name="bench_zone",
        zone_type="normal",
        polygon_norm=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        area_sqm=25.0,
        max_occupancy=15,
        density_limit=3.5,
        dwell_limit_sec=60,
        is_calibrated=True,
    )
    calm_env = EnvironmentSignal(available=False, stale=True)

    stop_event = threading.Event()
    measure_active = threading.Event()
    barrier = threading.Barrier(num_streams + 1)

    per_cam_counts = [0] * num_streams
    per_cam_latencies: list[list[float]] = [[] for _ in range(num_streams)]
    per_cam_capture_fails = [0] * num_streams

    def worker(cam_idx: int) -> None:
        cam_id = f"cam_{cam_idx}"
        scheduler.register(cam_id)
        tracker = PersonTracker("models/person-detector.pt", backend=backend)
        motion = PerZoneMotionAnalyzer()
        atzri = ATZRIEngine()
        # Trigger model load before barrier so warmup/measure don't mix init overhead
        _ = tracker.detect_and_track(frames[0])
        barrier.wait()

        f_idx = cam_idx * 7
        n_frames = len(frames)
        step = 0
        while not stop_event.is_set():
            frame = frames[f_idx % n_frames]
            f_idx += 1
            step += 1

            mean_ms = (sum(per_cam_latencies[cam_idx][-10:]) / len(per_cam_latencies[cam_idx][-10:])) if per_cam_latencies[cam_idx] else 0.0
            stride, _ = scheduler.compute_stride(cam_id, mean_inf_ms=mean_ms)
            if step % stride != 0:
                if measure_active.is_set():
                    scheduler.mark_adaptive_skipped(cam_id)
                continue

            if not scheduler.acquire_slot(timeout=0.25, camera_id=cam_id, stop_event=stop_event):
                continue

            t0 = time.perf_counter()
            try:
                tracks = tracker.detect_and_track(frame)
                mres = motion.analyze(frame, [zone]).get(zone.id)
                _ = atzri.assess_zone(
                    zone_id=zone.id,
                    zone_name=zone.name,
                    zone_type=zone.zone_type,
                    occupancy=len(tracks),
                    max_occupancy=zone.max_occupancy,
                    density_sqm=len(tracks) / zone.area_sqm,
                    density_limit=zone.density_limit,
                    motion_anomaly=mres.motion_anomaly if mres else 0.0,
                    flow_inconsistency=mres.flow_inconsistency if mres else 0.0,
                    reliability=1.0,
                    environment=calm_env,
                )
            finally:
                scheduler.release_slot()
            dt_ms = (time.perf_counter() - t0) * 1000.0
            scheduler.record_inference(cam_id, dt_ms)

            if measure_active.is_set():
                per_cam_counts[cam_idx] += 1
                per_cam_latencies[cam_idx].append(dt_ms)

        scheduler.unregister(cam_id)

    threads = [threading.Thread(target=worker, args=(i,), daemon=True, name=f"bench_{backend}_{num_streams}_{i}") for i in range(num_streams)]
    threads_before = threading.active_count()
    for t in threads:
        t.start()

    barrier.wait()
    time.sleep(warmup_sec)

    # Reset CPU baseline and start measurement window
    psutil.cpu_percent(interval=None)
    cpu_samples = []
    rss_samples = []
    measure_active.set()
    t_start = time.perf_counter()
    while (time.perf_counter() - t_start) < measure_sec:
        time.sleep(0.25)
        cpu_samples.append(psutil.cpu_percent(interval=None))
        rss_samples.append(proc.memory_info().rss / (1024 * 1024))
    measure_active.clear()
    elapsed = time.perf_counter() - t_start

    snap = scheduler.summary()
    stop_event.set()
    for t in threads:
        t.join(timeout=5.0)
    threads_after = threading.active_count()

    all_lats = sorted([v for sub in per_cam_latencies for v in sub])
    total_inf = sum(per_cam_counts)
    per_cam_fps_vals = [c / elapsed for c in per_cam_counts]
    starved = sum(1 for c in per_cam_counts if c == 0)

    cam_stats = snap.get("cameras", {})
    adaptive_skips = sum(c.get("adaptive_skipped_frames", 0) for c in cam_stats.values())
    queue_drops = sum(c.get("queue_overflow_drops", 0) for c in cam_stats.values())
    timeouts = sum(c.get("scheduler_timeouts", 0) for c in cam_stats.values())

    return {
        "config": f"{backend}_n{num_streams}",
        "backend": backend,
        "num_streams": num_streams,
        "trial": trial_idx,
        "elapsed_s": round(elapsed, 3),
        "total_inferences": total_inf,
        "aggregate_fps": round(total_inf / elapsed, 3),
        "per_camera_fps_mean": round(sum(per_cam_fps_vals) / num_streams, 3),
        "per_camera_fps_min": round(min(per_cam_fps_vals), 3),
        "per_camera_fps_max": round(max(per_cam_fps_vals), 3),
        "latency_p50_ms": round(percentile(all_lats, 0.50), 2),
        "latency_p95_ms": round(percentile(all_lats, 0.95), 2),
        "latency_p99_ms": round(percentile(all_lats, 0.99), 2),
        "cpu_pct_mean": round(sum(cpu_samples) / len(cpu_samples), 2) if cpu_samples else 0.0,
        "cpu_pct_max": round(max(cpu_samples), 2) if cpu_samples else 0.0,
        "peak_rss_mb": round(max(rss_samples), 2) if rss_samples else 0.0,
        "adaptive_skipped_frames": adaptive_skips,
        "capture_fails": sum(per_cam_capture_fails),
        "queue_overflow_drops": queue_drops,
        "scheduler_timeouts": timeouts,
        "peak_concurrent": snap.get("peak_concurrent_inferences", 0),
        "starved_cameras": starved,
        "worker_cleanup_ok": (threads_after <= threads_before),
    }


def summarize(trials: list[dict]) -> list[dict]:
    by_cfg: dict[str, list[dict]] = {}
    for r in trials:
        by_cfg.setdefault(r["config"], []).append(r)

    summary = []
    for cfg, grp in by_cfg.items():
        agg = [r["aggregate_fps"] for r in grp]
        cam = [r["per_camera_fps_mean"] for r in grp]
        p50 = [r["latency_p50_ms"] for r in grp]
        p95 = [r["latency_p95_ms"] for r in grp]
        p99 = [r["latency_p99_ms"] for r in grp]
        cpu = [r["cpu_pct_mean"] for r in grp]
        rss = [r["peak_rss_mb"] for r in grp]
        summary.append({
            "config": cfg,
            "backend": grp[0]["backend"],
            "num_streams": grp[0]["num_streams"],
            "n_trials": len(grp),
            "agg_fps_mean": round(statistics.mean(agg), 3),
            "agg_fps_sd": round(statistics.stdev(agg), 3) if len(agg) > 1 else 0.0,
            "per_cam_fps_mean": round(statistics.mean(cam), 3),
            "per_cam_fps_sd": round(statistics.stdev(cam), 3) if len(cam) > 1 else 0.0,
            "p50_ms_mean": round(statistics.mean(p50), 2),
            "p95_ms_mean": round(statistics.mean(p95), 2),
            "p99_ms_mean": round(statistics.mean(p99), 2),
            "cpu_pct_mean": round(statistics.mean(cpu), 2),
            "peak_rss_mb_max": round(max(rss), 2),
            "total_adaptive_skips": sum(r["adaptive_skipped_frames"] for r in grp),
            "total_queue_drops": sum(r["queue_overflow_drops"] for r in grp),
            "total_timeouts": sum(r["scheduler_timeouts"] for r in grp),
            "max_peak_concurrent": max(r["peak_concurrent"] for r in grp),
            "total_starved_cameras": sum(r["starved_cameras"] for r in grp),
            "all_cleanup_ok": all(r["worker_cleanup_ok"] for r in grp),
        })
    return summary


def main() -> None:
    frames = load_ram_frames()
    configs = [
        ("pytorch", 1),
        ("pytorch", 2),
        ("pytorch", 4),
        ("pytorch", 6),
        ("onnx", 1),
    ]
    all_trials = []
    for backend, n_streams in configs:
        for t in range(1, 6):
            res = run_single_trial(frames, num_streams=n_streams, backend=backend, trial_idx=t)
            all_trials.append(res)
            print(f"[{res['config']} t={t}] agg={res['aggregate_fps']} fps, cam={res['per_camera_fps_mean']} fps, p95={res['latency_p95_ms']} ms, timeouts={res['scheduler_timeouts']}")

    summary = summarize(all_trials)
    out = {
        "stage": "11.4",
        "warmup_sec": 1.0,
        "measure_sec": 5.0,
        "trials_per_config": 5,
        "scheduler_max_concurrent": 4,
        "summary": summary,
        "trials": all_trials,
    }
    with open("experiments/stage11/stage11_4_cpu_benchmarks.json", "w") as f:
        json.dump(out, f, indent=2)
    with open("experiments/stage11/stage11_4_cpu_benchmarks_trials.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(all_trials[0].keys()))
        w.writeheader()
        w.writerows(all_trials)
    with open("experiments/stage11/stage11_4_cpu_benchmarks_summary.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0].keys()))
        w.writeheader()
        w.writerows(summary)
    print("\nSUMMARY:")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
