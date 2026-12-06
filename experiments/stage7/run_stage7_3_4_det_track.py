import csv
import json
import os
import statistics
import time
from pathlib import Path
import cv2
import psutil
from ultralytics import YOLO


def read_all_frames(path: str):
    cap = cv2.VideoCapture(path)
    frames = []
    while True:
        ok, fr = cap.read()
        if not ok or fr is None:
            break
        frames.append(fr)
    cap.release()
    return frames


def eval_yolo(model_path: str, tracker_cfg: str, frames: list, label: str, video_name: str, conf: float = 0.25) -> dict:
    proc = psutil.Process(os.getpid())
    rss_before = proc.memory_info().rss / (1024 * 1024)
    t_load0 = time.perf_counter()
    model = YOLO(model_path, task="detect")
    load_ms = round((time.perf_counter() - t_load0) * 1000.0, 2)

    t_warm0 = time.perf_counter()
    model.track(frames[0], persist=True, classes=[0], conf=conf, tracker=tracker_cfg, verbose=False)
    warm_ms = round((time.perf_counter() - t_warm0) * 1000.0, 2)

    lats, counts, confs = [], [], []
    seen_ids = set()
    active_prev = set()
    id_churn = 0
    for fr in frames:
        t0 = time.perf_counter()
        res = model.track(fr, persist=True, classes=[0], conf=conf, tracker=tracker_cfg, verbose=False)
        lats.append((time.perf_counter() - t0) * 1000.0)
        cur_ids = set()
        if res and res[0].boxes is not None:
            boxes = res[0].boxes
            counts.append(len(boxes))
            if boxes.conf is not None:
                confs.extend([float(c) for c in boxes.conf.cpu().tolist()])
            if boxes.id is not None:
                cur_ids = {int(x) for x in boxes.id.cpu().tolist()}
        else:
            counts.append(0)
        seen_ids.update(cur_ids)
        if active_prev and cur_ids:
            id_churn += len(cur_ids - active_prev)
        active_prev = cur_ids

    rss_after = proc.memory_info().rss / (1024 * 1024)
    s = sorted(lats)
    cs = sorted(confs)
    return {
        "video": video_name,
        "label": label,
        "model_path": model_path,
        "tracker": tracker_cfg,
        "conf": conf,
        "frames": len(frames),
        "load_ms": load_ms,
        "warmup_ms": warm_ms,
        "fps": round(1000.0 / statistics.mean(lats), 2),
        "mean_ms": round(statistics.mean(lats), 2),
        "p50_ms": round(statistics.median(lats), 2),
        "p95_ms": round(s[min(len(s) - 1, int(0.95 * len(s)))], 2),
        "p99_ms": round(s[min(len(s) - 1, int(0.99 * len(s)))], 2),
        "mean_detections": round(statistics.mean(counts), 2),
        "max_detections": max(counts),
        "conf_median": round(statistics.median(cs), 3) if cs else None,
        "conf_mean": round(statistics.mean(cs), 3) if cs else None,
        "unique_track_ids": len(seen_ids),
        "id_churn_events": id_churn,
        "rss_delta_mb": round(rss_after - rss_before, 2),
    }


videos = ["samples/demo_crowd.mp4", "samples/crossing_test.mp4"]
all_rows = []
for v in videos:
    frames = read_all_frames(v)
    all_rows.append(eval_yolo("models/person-detector.pt", "bytetrack.yaml", frames, "YOLOv8n-PyTorch + ByteTrack", v))
    all_rows.append(eval_yolo("models/person-detector.onnx", "bytetrack.yaml", frames, "YOLOv8n-ONNX + ByteTrack", v))
    all_rows.append(eval_yolo("models/person-detector.pt", "botsort.yaml", frames, "YOLOv8n-PyTorch + BoT-SORT", v))

Path("experiments/stage7/stage7_3_4_results.json").write_text(json.dumps({"evaluation_basis": "unannotated_sample_videos_latency_and_continuity_only", "results": all_rows}, indent=2), encoding="utf-8")
with open("experiments/stage7/stage7_3_4_results.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(all_rows[0].keys()))
    w.writeheader()
    w.writerows(all_rows)
print(json.dumps(all_rows, indent=2))
