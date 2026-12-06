"""Stage 5.2: Reproducible AI detection & tracking evaluation on local sample videos."""
from __future__ import annotations

import json
import os
import statistics
import time
from pathlib import Path

import cv2
import psutil
from ultralytics import YOLO


def _read_frames(video_path: str, limit: int = 45) -> list:
    cap = cv2.VideoCapture(video_path)
    frames = []
    while len(frames) < limit:
        ok, frame = cap.read()
        if not ok:
            break
        frames.append(frame)
    cap.release()
    return frames


def eval_detector_opencv_hog(frames: list) -> dict:
    hog = cv2.HOGDescriptor()
    hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
    lats, counts = [], []
    for f in frames:
        t0 = time.perf_counter()
        rects, _ = hog.detectMultiScale(f, winStride=(8, 8), padding=(8, 8), scale=1.05)
        lats.append((time.perf_counter() - t0) * 1000.0)
        counts.append(len(rects))
    s = sorted(lats)
    return {
        "model": "OpenCV HOG+SVM",
        "frames": len(frames),
        "fps": round(1000.0 / statistics.mean(lats), 2),
        "mean_latency_ms": round(statistics.mean(lats), 2),
        "p95_latency_ms": round(s[int(0.95 * len(s)) - 1], 2),
        "mean_count": round(statistics.mean(counts), 2),
        "counts": counts,
    }


def eval_yolo_tracker(model_path: str, tracker_cfg: str, frames: list, label: str, conf: float = 0.25) -> dict:
    proc = psutil.Process(os.getpid())
    rss_before = proc.memory_info().rss / (1024 * 1024)
    model = YOLO(model_path, task="detect")
    # Warmup
    model.track(frames[0], persist=True, classes=[0], conf=conf, tracker=tracker_cfg, verbose=False)
    lats, counts = [], []
    seen_ids: set[int] = set()
    active_prev: set[int] = set()
    id_churn_events = 0
    for f in frames:
        t0 = time.perf_counter()
        res = model.track(f, persist=True, classes=[0], conf=conf, tracker=tracker_cfg, verbose=False)
        lats.append((time.perf_counter() - t0) * 1000.0)
        cur_ids: set[int] = set()
        if res and res[0].boxes is not None:
            boxes = res[0].boxes
            counts.append(len(boxes))
            if boxes.id is not None:
                cur_ids = {int(x) for x in boxes.id.cpu().tolist()}
        else:
            counts.append(0)
        seen_ids.update(cur_ids)
        if active_prev and cur_ids:
            # Count newly appearing IDs while total count stays stable as potential fragmentation/switch proxy
            new_ids = cur_ids - active_prev
            id_churn_events += len(new_ids)
        active_prev = cur_ids
    rss_after = proc.memory_info().rss / (1024 * 1024)
    s = sorted(lats)
    return {
        "label": label,
        "model_path": model_path,
        "tracker": tracker_cfg,
        "conf": conf,
        "frames": len(frames),
        "fps": round(1000.0 / statistics.mean(lats), 2),
        "mean_latency_ms": round(statistics.mean(lats), 2),
        "p95_latency_ms": round(s[int(0.95 * len(s)) - 1], 2),
        "mean_count": round(statistics.mean(counts), 2),
        "unique_track_ids": len(seen_ids),
        "id_churn_events": id_churn_events,
        "rss_delta_mb": round(rss_after - rss_before, 1),
        "counts": counts,
    }


def main() -> None:
    frames = _read_frames("samples/demo_crowd.mp4", limit=45)
    hog_res = eval_detector_opencv_hog(frames)
    pt_byte = eval_yolo_tracker("models/person-detector.pt", "bytetrack.yaml", frames, "YOLOv8n-PyTorch + ByteTrack", conf=0.25)
    onnx_byte = eval_yolo_tracker("models/person-detector.onnx", "bytetrack.yaml", frames, "YOLOv8n-ONNX + ByteTrack", conf=0.25)
    pt_bot = eval_yolo_tracker("models/person-detector.pt", "botsort.yaml", frames, "YOLOv8n-PyTorch + BoT-SORT (no-ReID)", conf=0.25)

    # Strip per-frame count arrays from JSON summary after computing model-to-model count agreement vs PyTorch+ByteTrack
    base_counts = pt_byte["counts"]
    for item in (hog_res, pt_byte, onnx_byte, pt_bot):
        c = item.pop("counts")
        item["mean_abs_count_diff_vs_yolov8n_pt"] = round(sum(abs(a - b) for a, b in zip(c, base_counts)) / len(base_counts), 3)

    out = {
        "video": "samples/demo_crowd.mp4",
        "frames_evaluated": len(frames),
        "evaluation_basis": "model_to_model_agreement_no_human_ground_truth",
        "detectors_and_trackers": [pt_byte, onnx_byte, pt_bot, hog_res],
    }
    Path("docs/stage5_2_model_eval_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
