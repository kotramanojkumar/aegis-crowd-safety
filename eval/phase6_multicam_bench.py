"""Phase 6 Multi-Camera CPU Scalability Benchmark (SIMULATED camera streams).

Measures real ONNX Runtime CPU inference (YOLOX-Nano), ByteTrack tracking,
throughput (aggregate & per-stream FPS), p50/p95 inference latency, process CPU%,
and RSS memory across 1, 4, and 9 round-robin camera streams on the local host.

All camera frames are generated in RAM by ``SimulatedCameraAdapter``
(``is_simulated=True``) with zero disk persistence.
"""

from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import platform
import time
from typing import Sequence

import numpy as np
import psutil

from edge.camera_adapters.simulated import SimulatedCameraAdapter
from edge.detection.yolox_onnx import YOLOXNanoDetector
from edge.telemetry.pipeline import CPUAwareScheduler, EdgeVisionPipeline
from edge.tracking.bytetrack import ByteTracker


@dataclass(frozen=True, slots=True)
class StreamBenchResult:
    """Measured scalability metrics for a single stream-count configuration."""

    is_simulated: bool
    streams: int
    total_frames: int
    elapsed_s: float
    aggregate_fps: float
    per_stream_fps: float
    inference_p50_ms: float
    inference_p95_ms: float
    cpu_percent: float
    rss_mb: float


def run_stream_benchmark(
    num_streams: int,
    *,
    detector: YOLOXNanoDetector,
    frames_per_stream: int = 30,
    warmup_frames: int = 5,
    width: int = 640,
    height: int = 360,
) -> StreamBenchResult:
    """Benchmark ``num_streams`` round-robin EdgeVisionPipeline instances on CPU."""
    if num_streams < 1:
        raise ValueError("num_streams must be >= 1")
    if frames_per_stream < 1:
        raise ValueError("frames_per_stream must be >= 1")

    cameras = [
        SimulatedCameraAdapter(
            camera_id=f"sim-bench-{idx + 1:02d}",
            width=width,
            height=height,
            fps=30.0,
        )
        for idx in range(num_streams)
    ]
    pipelines: list[EdgeVisionPipeline] = []
    for idx, cam in enumerate(cameras):
        cam.open()
        pipelines.append(
            EdgeVisionPipeline(
                cam,
                detector=detector,
                tracker=ByteTracker(),
                # Generous budget so CPUAwareScheduler never drops frames during
                # raw scalability measurement.
                scheduler=CPUAwareScheduler(
                    frame_budget_ms=10_000.0,
                    max_cpu_percent=10_000.0,
                ),
                zone_id=f"bench-zone-{idx + 1:02d}",
            )
        )

    proc = psutil.Process()
    logical_cores = max(1, psutil.cpu_count(logical=True) or 1)

    try:
        # Warm-up pass (populates ONNX Runtime thread pools & allocator caches).
        for _ in range(warmup_frames):
            for pipe in pipelines:
                pipe.step()

        inference_latencies_ms: list[float] = []
        # Prime non-blocking CPU% interval right before timed measurement.
        proc.cpu_percent(interval=None)
        t_start = time.perf_counter()

        for _ in range(frames_per_stream):
            for pipe in pipelines:
                step_res = pipe.step()
                if step_res is not None:
                    inference_latencies_ms.append(step_res.inference_ms)

        elapsed_s = max(time.perf_counter() - t_start, 1e-6)
        raw_cpu_pct = float(proc.cpu_percent(interval=None))
        cpu_percent = raw_cpu_pct / float(logical_cores)
        rss_mb = float(proc.memory_info().rss) / (1024.0 * 1024.0)
    finally:
        for cam in cameras:
            cam.close()

    total_frames = len(inference_latencies_ms)
    aggregate_fps = total_frames / elapsed_s
    per_stream_fps = aggregate_fps / float(num_streams)

    if inference_latencies_ms:
        arr = np.asarray(inference_latencies_ms, dtype=np.float64)
        p50_ms = float(np.percentile(arr, 50.0))
        p95_ms = float(np.percentile(arr, 95.0))
    else:
        p50_ms = 0.0
        p95_ms = 0.0

    return StreamBenchResult(
        is_simulated=True,
        streams=num_streams,
        total_frames=total_frames,
        elapsed_s=round(elapsed_s, 4),
        aggregate_fps=round(aggregate_fps, 2),
        per_stream_fps=round(per_stream_fps, 2),
        inference_p50_ms=round(p50_ms, 2),
        inference_p95_ms=round(p95_ms, 2),
        cpu_percent=round(cpu_percent, 2),
        rss_mb=round(rss_mb, 2),
    )


def run_benchmark_suite(
    stream_counts: Sequence[int] = (1, 4, 9),
    *,
    model_path: str | Path = "models/yolox_nano.onnx",
    frames_per_stream: int = 30,
    warmup_frames: int = 5,
) -> list[StreamBenchResult]:
    """Run the multi-camera scalability suite across requested stream counts."""
    detector = YOLOXNanoDetector(model_path)
    return [
        run_stream_benchmark(
            count,
            detector=detector,
            frames_per_stream=frames_per_stream,
            warmup_frames=warmup_frames,
        )
        for count in stream_counts
    ]


def _parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Phase 6 multi-camera CPU scalability benchmark (SIMULATED streams)."
    )
    parser.add_argument(
        "--streams",
        type=int,
        nargs="+",
        default=[1, 4, 9],
        help="Stream counts to benchmark (default: 1 4 9).",
    )
    parser.add_argument(
        "--frames-per-stream",
        type=int,
        default=30,
        help="Measured frames per stream after warm-up (default: 30).",
    )
    parser.add_argument(
        "--warmup-frames",
        type=int,
        default=5,
        help="Warm-up frames per stream before timing (default: 5).",
    )
    parser.add_argument(
        "--model-path",
        type=str,
        default="models/yolox_nano.onnx",
        help="Path to YOLOX-Nano ONNX model (default: models/yolox_nano.onnx).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Emit JSON output only.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    results = run_benchmark_suite(
        args.streams,
        model_path=args.model_path,
        frames_per_stream=args.frames_per_stream,
        warmup_frames=args.warmup_frames,
    )

    payload = {
        "is_simulated": True,
        "platform": platform.platform(),
        "logical_cpus": os.cpu_count(),
        "model_path": args.model_path,
        "frames_per_stream": args.frames_per_stream,
        "warmup_frames": args.warmup_frames,
        "results": [asdict(r) for r in results],
    }

    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    print("=== Phase 6 Multi-Camera CPU Scalability Benchmark ===")
    print(
        f"is_simulated=True | platform={payload['platform']} | "
        f"logical_cpus={payload['logical_cpus']} | model={args.model_path}"
    )
    print(
        f"{'streams':>7} {'total_frames':>12} {'elapsed_s':>9} "
        f"{'aggregate_fps':>13} {'per_stream_fps':>14} "
        f"{'inference_p50_ms':>16} {'inference_p95_ms':>16} "
        f"{'cpu_percent':>11} {'rss_mb':>8}"
    )
    for r in results:
        print(
            f"{r.streams:>7d} {r.total_frames:>12d} {r.elapsed_s:>9.4f} "
            f"{r.aggregate_fps:>13.2f} {r.per_stream_fps:>14.2f} "
            f"{r.inference_p50_ms:>16.2f} {r.inference_p95_ms:>16.2f} "
            f"{r.cpu_percent:>11.2f} {r.rss_mb:>8.2f}"
        )
    print("\nJSON Summary:")
    print(json.dumps(payload, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
