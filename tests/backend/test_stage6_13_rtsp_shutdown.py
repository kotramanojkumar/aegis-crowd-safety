"""Stage 6.13: Bounded RTSP/slow-stream shutdown, reconnect, and resource cleanup tests."""
from __future__ import annotations

import socket
import threading
import time

from vision import pipeline as vp
from vision.pipeline import CameraStreamWorker
from vision.scheduler import get_scheduler


def test_unreachable_rtsp_worker_stops_cleanly_within_timeout():
    sched = get_scheduler()
    before_active = sched.summary()["active_inferences"]
    w = CameraStreamWorker(
        camera_id="rtsp-unreach-1",
        source_type="rtsp",
        source_uri="rtsp://127.0.0.1:59999/invalid",
    )
    w.start()
    time.sleep(0.35)
    t0 = time.perf_counter()
    w.stop()
    stop_sec = time.perf_counter() - t0

    assert stop_sec < 3.5
    assert w._thread is not None and not w._thread.is_alive()
    assert w.metrics.status == "offline"
    assert sched.summary()["active_inferences"] == before_active
    assert "rtsp-unreach-1" not in sched.summary()["cameras"]


def test_slow_unresponsive_tcp_stream_times_out_and_stops_cleanly():
    # Bind a local TCP socket that accepts connections and sends nothing (slow/stalled stream)
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(2)
    port = srv.getsockname()[1]
    accepted = []
    stop_srv = threading.Event()

    def accept_loop():
        srv.settimeout(0.2)
        while not stop_srv.is_set():
            try:
                conn, _ = srv.accept()
                accepted.append(conn)
            except TimeoutError:
                continue
            except OSError:
                break

    th = threading.Thread(target=accept_loop, daemon=True)
    th.start()
    try:
        t0 = time.perf_counter()
        ok, info = vp.test_source_connection("rtsp", f"rtsp://127.0.0.1:{port}/stalled")
        probe_sec = time.perf_counter() - t0
        assert ok is False
        assert probe_sec < 3.5

        w = CameraStreamWorker(
            camera_id="rtsp-stalled-1",
            source_type="rtsp",
            source_uri=f"rtsp://127.0.0.1:{port}/stalled",
        )
        w.start()
        time.sleep(0.3)
        t1 = time.perf_counter()
        w.stop()
        assert (time.perf_counter() - t1) < 3.5
        assert w._thread is not None and not w._thread.is_alive()
    finally:
        stop_srv.set()
        for c in accepted:
            try:
                c.close()
            except OSError:
                pass
        srv.close()
        th.join(timeout=1.0)


def test_rtsp_repeated_start_stop_and_valid_sample_video():
    for _ in range(2):
        w_bad = CameraStreamWorker(
            camera_id="rtsp-reconn-1",
            source_type="rtsp",
            source_uri="rtsp://127.0.0.1:59999/invalid",
        )
        w_bad.start()
        time.sleep(0.2)
        w_bad.stop()
        assert w_bad._thread is not None and not w_bad._thread.is_alive()

    w_good = CameraStreamWorker(
        camera_id="sample-valid-1",
        source_type="file",
        source_uri="samples/demo_crowd.mp4",
        model_path="models/person-detector.pt",
    )
    w_good.start()
    deadline = time.perf_counter() + 20.0
    while time.perf_counter() < deadline and w_good.metrics.fps <= 0.0:
        time.sleep(0.25)
    fps = w_good.metrics.fps
    st = w_good.metrics.status
    w_good.stop()
    assert st == "online"
    assert fps > 0.0
    assert w_good._thread is not None and not w_good._thread.is_alive()
    assert len(w_good.ring) == 0
