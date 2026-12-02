"""Standalone Vision worker: reads video source, runs YOLO+ByteTrack, publishes per-frame telemetry to Redis."""
from __future__ import annotations

import json
import logging
import os
import time
from datetime import datetime, timezone
from pathlib import Path

import cv2

from vision.pipeline import PersonTracker, open_capture

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s [vision] %(message)s")
logger = logging.getLogger("crowdsafety.vision")


def main() -> None:
    redis_url = os.getenv("CS_REDIS_URL", "redis://localhost:6379/0")
    source_type = os.getenv("CS_DEMO_SOURCE_TYPE", "file")
    source_uri = os.getenv("CS_DEMO_VIDEO", "samples/demo.mp4")
    camera_id = os.getenv("CS_DEMO_CAMERA_ID", "demo-cam-1")

    tracker = PersonTracker()
    r_client = None
    try:
        import redis

        r_client = redis.Redis.from_url(redis_url, socket_connect_timeout=1.0, socket_timeout=1.0)
        r_client.ping()
        logger.info("Connected to Redis at %s", redis_url)
    except Exception as exc:
        logger.warning("Redis unavailable (%s); vision worker will log telemetry locally", exc)
        r_client = None

    while True:
        if source_type == "file" and not Path(source_uri).exists():
            logger.error("Demo video not found at %s", source_uri)
            time.sleep(2.0)
            continue

        cap, _ = open_capture(source_type, source_uri)
        if not cap.isOpened():
            logger.error("Failed to open video source: %s (%s)", source_uri, source_type)
            time.sleep(2.0)
            continue

        logger.info("Opened video source %s; starting YOLO+ByteTrack loop", source_uri)
        try:
            while True:
                ok, frame = cap.read()
                if not ok or frame is None:
                    if source_type == "file":
                        cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                        ok, frame = cap.read()
                    if not ok or frame is None:
                        break

                t0 = time.perf_counter()
                tracks = tracker.detect_and_track(frame)
                inf_ms = round((time.perf_counter() - t0) * 1000.0, 1)

                payload = {
                    "schema_version": "1.0",
                    "camera_id": camera_id,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "inference_ms": inf_ms,
                    "tracks_count": len(tracks),
                    "tracks": [
                        {"track_id": p.track_id, "bbox": list(p.bbox), "confidence": round(p.confidence, 3)}
                        for p in tracks
                    ],
                }
                if r_client is not None:
                    try:
                        r_client.publish("vision.telemetry", json.dumps(payload))
                    except Exception as exc:
                        logger.warning("Redis publish failed: %s", exc)
                time.sleep(0.08)
        finally:
            cap.release()
        time.sleep(1.0)


if __name__ == "__main__":
    main()
