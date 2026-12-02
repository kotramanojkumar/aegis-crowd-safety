"""End-to-end vision benchmark: FPS, detection+tracking latency, and analytics latency."""
from __future__ import annotations

import time
from pathlib import Path

import cv2

from vision.analytics import AlertRuleConfig, CrowdAnalyticsEngine, TripwireConfig, ZoneConfig
from vision.pipeline import PersonTracker


def main() -> None:
    clip = Path("samples/demo_crowd.mp4")
    cap = cv2.VideoCapture(str(clip))
    if not cap.isOpened():
        raise RuntimeError("Unable to open samples/demo_crowd.mp4")

    tracker = PersonTracker()
    analytics = CrowdAnalyticsEngine()
    zone = ZoneConfig("z1", "Main", "normal", [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]], 25.0, 20, 3.5, 60, True)
    tw = TripwireConfig("tw1", "Gate", [[0.1, 0.5], [0.9, 0.5]], [0.0, -1.0])
    rules = [AlertRuleConfig("r1", "z1", "overcrowding", "warning", cooldown_sec=30)]

    inf_times = []
    ana_times = []
    frames = 0
    t_total_0 = time.perf_counter()

    while frames < 30:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        t0 = time.perf_counter()
        tracks = tracker.detect_and_track(frame)
        t1 = time.perf_counter()
        h, w = frame.shape[:2]
        tracks_norm = [(p.track_id, ((p.bbox[0] + p.bbox[2]) * 0.5) / w, p.bbox[3] / h) for p in tracks]
        zm, _ = analytics.evaluate(tracks_norm, [zone], [tw])
        _ = analytics.evaluate_rules(zm, [zone], rules)
        t2 = time.perf_counter()

        inf_times.append((t1 - t0) * 1000.0)
        ana_times.append((t2 - t1) * 1000.0)
        frames += 1

    cap.release()
    total_s = time.perf_counter() - t_total_0
    avg_inf = sum(inf_times) / max(1, len(inf_times))
    avg_ana = sum(ana_times) / max(1, len(ana_times))
    fps = frames / max(1e-6, total_s)
    print(f"Frames processed: {frames}")
    print(f"End-to-end FPS: {fps:.2f}")
    print(f"Mean YOLO+ByteTrack latency: {avg_inf:.2f} ms (incl. first-frame model load: {max(inf_times):.2f} ms)")
    print(f"Mean Analytics+Rules latency: {avg_ana:.4f} ms")


if __name__ == "__main__":
    main()
