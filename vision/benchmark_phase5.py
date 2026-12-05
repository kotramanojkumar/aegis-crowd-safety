"""Phase 5.10: Reproducible Load & Stress Benchmark Suite (1/2/4/8 simulated streams + concurrent API reads)."""
from __future__ import annotations

import json
import os
import platform
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil
from fastapi.testclient import TestClient

from backend.app.cache import ScopedTTLCache
from vision.predictive_ai import AdvancedDensityEstimator, PredictiveCongestionEngine, ZoneObservation


def _percentile(vals: list[float], pct: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    return round(s[min(len(s) - 1, int(pct * (len(s) - 1)))], 3)


def benchmark_stream_scaling(stream_counts: tuple[int, ...] = (1, 2, 4, 8), frames_per_stream: int = 30) -> list[dict]:
    """Measure multi-stream analytics & prediction throughput (simulated stream frames, not physical RTSP cameras)."""
    results = []
    proc = psutil.Process(os.getpid())
    for n_streams in stream_counts:
        predictor = PredictiveCongestionEngine()
        latencies_ms: list[float] = []
        t_start = time.perf_counter()

        def run_stream(sid: int) -> None:
            for f in range(frames_per_stream):
                t0 = time.perf_counter()
                AdvancedDensityEstimator.estimate(
                    occupancy=15 + (f % 10),
                    area_sqm=25.0,
                    capacity=50,
                    is_calibrated=True,
                    track_points_norm=[(0.3, 0.4), (0.6, 0.5)],
                )
                predictor.push_and_predict(
                    ZoneObservation(f"stream-{sid}", 15 + (f % 10), 50, 0.7, 3, 2, 0.8, 0.1, False)
                )
                latencies_ms.append((time.perf_counter() - t0) * 1000.0)

        with ThreadPoolExecutor(max_workers=n_streams) as pool:
            list(pool.map(run_stream, range(n_streams)))

        elapsed = max(0.001, time.perf_counter() - t_start)
        total_frames = n_streams * frames_per_stream
        results.append(
            {
                "simulated_streams": n_streams,
                "total_frames": total_frames,
                "elapsed_sec": round(elapsed, 3),
                "aggregate_fps": round(total_frames / elapsed, 1),
                "fps_per_stream": round((total_frames / elapsed) / n_streams, 1),
                "p50_ms": _percentile(latencies_ms, 0.50),
                "p95_ms": _percentile(latencies_ms, 0.95),
                "p99_ms": _percentile(latencies_ms, 0.99),
                "rss_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
            }
        )
    return results


def benchmark_api_and_cache() -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "bench_p5.sqlite3"
        os.environ["CS_DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
        os.environ["CS_JWT_SECRET"] = "bench-jwt-secret-phase5-key-32bytes!"

        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker
        from backend.app import db as db_mod
        from backend.app.config import get_settings

        get_settings.cache_clear()
        eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
        db_mod.engine = eng
        db_mod.SessionLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

        from backend.app.main import create_app

        app = create_app()
        lats: list[float] = []
        with TestClient(app) as tc:
            tok = tc.post("/api/v1/auth/setup", json={"username": "bench_admin", "password": "strong-password-123"}).json()["access_token"]
            h = {"Authorization": f"Bearer {tok}"}

            for _ in range(40):
                t0 = time.perf_counter()
                r = tc.get("/api/v1/incidents", headers=h)
                assert r.status_code == 200
                lats.append((time.perf_counter() - t0) * 1000.0)

        eng.dispose()
        get_settings.cache_clear()

    # Cache hit vs miss microbenchmark
    cache = ScopedTTLCache()
    t0 = time.perf_counter()
    cache.get_or_load("venue_cfg", "v1", "k", lambda: {"limit": 3.5})
    miss_ms = (time.perf_counter() - t0) * 1000.0
    t1 = time.perf_counter()
    cache.get_or_load("venue_cfg", "v1", "k", lambda: {"limit": 3.5})
    hit_ms = (time.perf_counter() - t1) * 1000.0

    return {
        "api_reads_evaluated": len(lats),
        "api_p50_ms": _percentile(lats, 0.50),
        "api_p95_ms": _percentile(lats, 0.95),
        "api_p99_ms": _percentile(lats, 0.99),
        "cache_miss_ms": round(miss_ms, 4),
        "cache_hit_ms": round(hit_ms, 4),
    }


def run_phase5_benchmarks(output_path: Path | None = None) -> dict:
    report = {
        "benchmark_version": "5.0",
        "note": "Stream scaling uses simulated camera analytics frames (not physical RTSP cameras).",
        "hardware": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_cores_logical": os.cpu_count(),
        },
        "stream_scaling": benchmark_stream_scaling(),
        "api_and_cache": benchmark_api_and_cache(),
    }
    if output_path:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


if __name__ == "__main__":
    out = Path(__file__).resolve().parents[1] / "docs" / "phase5_benchmark_results.json"
    res = run_phase5_benchmarks(out)
    print(json.dumps(res, indent=2))
