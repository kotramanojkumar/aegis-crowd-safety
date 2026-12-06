import json
import os
import statistics
import time
from pathlib import Path
import numpy as np
import psutil

from vision.analytics import AlertRuleConfig, TripwireConfig, ZoneConfig
from vision.pipeline import CameraStreamWorker, PersonTracker
from vision.scheduler import get_scheduler


def snapshot_tree(root: str) -> dict[str, tuple[int, float]]:
    p = Path(root)
    if not p.exists():
        return {}
    return {str(f): (f.stat().st_size, round(f.stat().st_mtime, 2)) for f in p.rglob("*") if f.is_file()}


warm = PersonTracker(model_path="models/person-detector.pt")
warm.detect_and_track(np.zeros((360, 640, 3), dtype=np.uint8))

proc = psutil.Process(os.getpid())
before_data = snapshot_tree("data")

z_full = ZoneConfig(
    id="z-usb-1",
    name="Webcam Test Zone",
    zone_type="restricted",
    polygon_norm=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
    area_sqm=12.0,
    max_occupancy=5,
    density_limit=2.0,
    dwell_limit_sec=30,
    is_calibrated=True,
)
tw = TripwireConfig(id="tw-usb-1", name="Center Line", line_norm=[[0.5, 0.1], [0.5, 0.9]], direction_vec=[1.0, 0.0])
rule = AlertRuleConfig(id="r-usb-1", zone_id="z-usb-1", rule_type="intrusion", severity="warning", cooldown_sec=2)

# --- 4.1 Single physical USB webcam ---
alerts_usb = []
w_usb = CameraStreamWorker(
    camera_id="phys-usb-0",
    source_type="webcam",
    source_uri="0",
    model_path="models/person-detector.pt",
    on_alert=lambda cid, v, sk, ck: alerts_usb.append({"cam": cid, "type": v.alert_type, "sk": sk, "ck": ck}),
)
w_usb.update_geometry([z_full], [tw], [rule])
w_usb.start()
time.sleep(6.0)
usb_jpg = w_usb.get_jpeg(blur_faces=True)
usb_shape = list(w_usb._raw_frame.shape) if w_usb._raw_frame is not None else []
usb_metrics = {
    "status": w_usb.metrics.status,
    "resolution": f"{usb_shape[1]}x{usb_shape[0]}" if len(usb_shape) >= 2 else "unknown",
    "fps": w_usb.metrics.fps,
    "inference_ms": w_usb.metrics.inference_ms,
    "p95_ms": w_usb.metrics.p95_inference_ms,
    "tracks_count": w_usb.metrics.tracks_count,
    "zones": [{"occ": z.occupancy, "atzri": z.atzri_score, "level": z.atzri_level} for z in w_usb.metrics.zones],
    "alerts_triggered": len(alerts_usb),
    "jpeg_bytes_with_blur": len(usb_jpg) if usb_jpg else 0,
    "dropped_frames": w_usb.metrics.dropped_frames,
    "adaptive_skipped_frames": w_usb.metrics.adaptive_skipped_frames,
}
w_usb.stop()
usb_cleanup = {
    "thread_alive_after_stop": bool(w_usb._thread and w_usb._thread.is_alive()),
    "ring_len_after_stop": len(w_usb.ring),
    "tracks_after_stop": w_usb.metrics.tracks_count,
    "status_after_stop": w_usb.metrics.status,
}

# Reconnect check
w_usb2 = CameraStreamWorker("phys-usb-0", "webcam", "0", model_path="models/person-detector.pt")
w_usb2.start()
time.sleep(2.5)
usb_reconnect_status = w_usb2.metrics.status
w_usb2.stop()

# --- 4.2 Dual-stream: 1 Physical USB + 1 Sample Video + 1 Unreachable RTSP isolation ---
sched = get_scheduler()
with sched._lock:
    sched._total_timeouts = 0
    sched._saturation_events = 0
    sched._peak_concurrent = 0
psutil.cpu_percent(interval=None)
rss_start = round(proc.memory_info().rss / (1024 * 1024), 2)

w_p = CameraStreamWorker("dual-phys-usb", "webcam", "0", model_path="models/person-detector.pt")
w_s = CameraStreamWorker("dual-sim-file", "file", "samples/demo_crowd.mp4", model_path="models/person-detector.pt")
w_bad = CameraStreamWorker("dual-bad-rtsp", "rtsp", "rtsp://127.0.0.1:59999/invalid")

w_p.start()
w_s.start()
w_bad.start()
cpu_samples = []
t0 = time.perf_counter()
while time.perf_counter() - t0 < 8.0:
    time.sleep(0.5)
    cpu_samples.append(psutil.cpu_percent(interval=None))

rss_end = round(proc.memory_info().rss / (1024 * 1024), 2)
sched_sum = sched.summary()

dual_res = {
    "physical_usb_fps": w_p.metrics.fps,
    "physical_usb_p95_ms": w_p.metrics.p95_inference_ms,
    "physical_usb_drops": w_p.metrics.dropped_frames,
    "physical_usb_skips": w_p.metrics.adaptive_skipped_frames,
    "simulated_file_fps": w_s.metrics.fps,
    "simulated_file_p95_ms": w_s.metrics.p95_inference_ms,
    "simulated_file_drops": w_s.metrics.dropped_frames,
    "simulated_file_skips": w_s.metrics.adaptive_skipped_frames,
    "aggregate_active_fps": round(w_p.metrics.fps + w_s.metrics.fps, 2),
    "unreachable_rtsp_status": w_bad.metrics.status,
    "cpu_mean_pct": round(statistics.mean(cpu_samples), 1),
    "rss_start_mb": rss_start,
    "rss_end_mb": rss_end,
    "peak_concurrent": sched_sum["peak_concurrent_inferences"],
    "scheduler_timeouts": sched_sum["scheduler_timeouts"],
}

w_p.stop()
w_s.stop()
w_bad.stop()

after_data = snapshot_tree("data")
privacy_res = {
    "new_files_in_data": sorted(set(after_data) - set(before_data)),
    "modified_files_in_data": [k for k in set(after_data) & set(before_data) if after_data[k] != before_data[k]],
}

out = {
    "single_usb_webcam": usb_metrics,
    "usb_cleanup": usb_cleanup,
    "usb_reconnect_status": usb_reconnect_status,
    "dual_stream_phys_plus_sim_plus_bad_rtsp": dual_res,
    "privacy_fs_check": privacy_res,
}
Path("experiments/stage7/stage7_1_physical_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print(json.dumps(out, indent=2))
