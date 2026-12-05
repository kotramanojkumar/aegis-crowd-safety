"""Reproducible CPU/Intel inference benchmark: PyTorch vs ONNX Runtime vs OpenVINO.

Measures model load time, warmup time, FPS, mean/p95 latency, CPU%, RSS memory,
and detection equivalence (IoU >= 0.5 precision/recall & count MAE vs PyTorch).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import time
from pathlib import Path

import cv2
import numpy as np
import psutil

from vision.pipeline import DEFAULT_MODEL_PATH, PersonTracker

ROOT = Path(__file__).resolve().parent.parent


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    if inter <= 0:
        return 0.0
    area_a = max(1, (ax2 - ax1) * (ay2 - ay1))
    area_b = max(1, (bx2 - bx1) * (by2 - by1))
    return inter / float(area_a + area_b - inter)


def _match_detections(
    ref: list[tuple[tuple[int, int, int, int], float]],
    cand: list[tuple[tuple[int, int, int, int], float]],
    iou_thresh: float = 0.5,
) -> tuple[int, int, int, list[float], list[float]]:
    used: set[int] = set()
    tp = 0
    ious: list[float] = []
    conf_diffs: list[float] = []
    for r_box, r_conf in ref:
        best_iou = 0.0
        best_j = -1
        for j, (c_box, _) in enumerate(cand):
            if j in used:
                continue
            v = _iou(r_box, c_box)
            if v > best_iou:
                best_iou = v
                best_j = j
        if best_j >= 0 and best_iou >= iou_thresh:
            used.add(best_j)
            tp += 1
            ious.append(best_iou)
            conf_diffs.append(abs(r_conf - cand[best_j][1]))
    fp = len(cand) - tp
    fn = len(ref) - tp
    return tp, fp, fn, ious, conf_diffs


def _load_frames(video_path: Path, max_frames: int) -> list[np.ndarray]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Unable to open video {video_path}")
    frames: list[np.ndarray] = []
    while len(frames) < max_frames:
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        frames.append(frame)
    cap.release()
    if not frames:
        raise RuntimeError(f"No frames read from {video_path}")
    return frames


def ensure_exports(pt_path: Path) -> dict[str, dict]:
    from ultralytics import YOLO

    info: dict[str, dict] = {
        "pytorch": {"path": str(pt_path), "exists": pt_path.exists()},
    }
    model = YOLO(str(pt_path))

    onnx_path = PersonTracker.resolve_backend_path(pt_path, "onnx")
    if not onnx_path.exists():
        try:
            import onnx  # noqa: F401
            model.export(format="onnx", imgsz=640, verbose=False)
        except Exception as exc:
            info["onnx"] = {"path": str(onnx_path), "exists": False, "error": str(exc)}
    if "onnx" not in info:
        info["onnx"] = {"path": str(onnx_path), "exists": onnx_path.exists()}

    ov_path = PersonTracker.resolve_backend_path(pt_path, "openvino")
    if not ov_path.exists():
        try:
            import openvino  # noqa: F401
            model.export(format="openvino", imgsz=640, verbose=False)
        except Exception as exc:
            info["openvino"] = {"path": str(ov_path), "exists": False, "error": f"OpenVINO runtime not installed ({exc})"}
    if "openvino" not in info:
        info["openvino"] = {"path": str(ov_path), "exists": ov_path.exists()}
    return info


def benchmark_backend(
    pt_path: Path,
    backend: str,
    frames: list[np.ndarray],
    warmup_n: int = 5,
    baseline_dets: list[list[tuple[tuple[int, int, int, int], float]]] | None = None,
) -> tuple[dict, list[list[tuple[tuple[int, int, int, int], float]]]]:
    proc = psutil.Process(os.getpid())
    rss_before = proc.memory_info().rss / (1024 * 1024)

    t0 = time.perf_counter()
    tracker = PersonTracker(model_path=str(pt_path), backend=backend)
    tracker._ensure_model()
    load_ms = (time.perf_counter() - t0) * 1000.0

    if tracker.active_backend != backend:
        return {
            "backend": backend,
            "available": False,
            "active_backend": tracker.active_backend,
            "error": tracker.last_error,
        }, []

    # Warmup
    tw0 = time.perf_counter()
    for f in frames[: min(warmup_n, len(frames))]:
        tracker.detect_and_track(f)
    warmup_ms = (time.perf_counter() - tw0) * 1000.0

    # Reset tracker state for clean measurement
    tracker = PersonTracker(model_path=str(pt_path), backend=backend)
    tracker._ensure_model()
    for f in frames[: min(2, len(frames))]:
        tracker.detect_and_track(f)

    proc.cpu_percent(interval=None)
    latencies: list[float] = []
    cpu_samples: list[float] = []
    rss_peak = rss_before
    detections: list[list[tuple[tuple[int, int, int, int], float]]] = []

    t_wall0 = time.perf_counter()
    for f in frames:
        tf0 = time.perf_counter()
        people = tracker.detect_and_track(f)
        latencies.append((time.perf_counter() - tf0) * 1000.0)
        detections.append([(p.bbox, p.confidence) for p in people])
        cpu_samples.append(psutil.cpu_percent(interval=None))
        rss_now = proc.memory_info().rss / (1024 * 1024)
        if rss_now > rss_peak:
            rss_peak = rss_now
    total_sec = max(1e-6, time.perf_counter() - t_wall0)

    arr = np.array(latencies, dtype=float)
    metrics: dict = {
        "backend": backend,
        "available": True,
        "active_backend": tracker.active_backend,
        "frames_evaluated": len(frames),
        "load_time_ms": round(load_ms, 2),
        "warmup_time_ms": round(warmup_ms, 2),
        "fps": round(len(frames) / total_sec, 2),
        "mean_latency_ms": round(float(arr.mean()), 2),
        "p95_latency_ms": round(float(np.percentile(arr, 95)), 2),
        "cpu_percent_mean": round(float(np.mean(cpu_samples)) if cpu_samples else 0.0, 1),
        "rss_mb_before": round(rss_before, 1),
        "rss_mb_peak": round(rss_peak, 1),
        "rss_mb_delta": round(rss_peak - rss_before, 1),
    }

    if baseline_dets is not None:
        tp_sum = fp_sum = fn_sum = 0
        all_ious: list[float] = []
        all_confs: list[float] = []
        count_diffs: list[int] = []
        for ref, cand in zip(baseline_dets, detections):
            tp, fp, fn, ious, confs = _match_detections(ref, cand)
            tp_sum += tp
            fp_sum += fp
            fn_sum += fn
            all_ious.extend(ious)
            all_confs.extend(confs)
            count_diffs.append(abs(len(ref) - len(cand)))
        prec = tp_sum / max(1, tp_sum + fp_sum)
        rec = tp_sum / max(1, tp_sum + fn_sum)
        metrics["equivalence_vs_pytorch"] = {
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "mean_iou": round(float(np.mean(all_ious)) if all_ious else 0.0, 4),
            "mean_abs_conf_diff": round(float(np.mean(all_confs)) if all_confs else 0.0, 4),
            "count_mae": round(float(np.mean(count_diffs)) if count_diffs else 0.0, 3),
        }

    return metrics, detections


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark PyTorch vs ONNX Runtime vs OpenVINO")
    parser.add_argument("--video", default=str(ROOT / "samples" / "demo_crowd.mp4"))
    parser.add_argument("--model", default=DEFAULT_MODEL_PATH)
    parser.add_argument("--frames", type=int, default=45)
    parser.add_argument("--out", default=str(ROOT / "docs" / "inference_benchmark_results.json"))
    args = parser.parse_args()

    pt_path = Path(args.model)
    frames = _load_frames(Path(args.video), args.frames)
    exports = ensure_exports(pt_path)

    ov_devices: list[str] = []
    try:
        import openvino as ov

        ov_devices = ov.Core().available_devices
    except Exception:
        pass

    pt_metrics, baseline_dets = benchmark_backend(pt_path, "pytorch", frames)
    onnx_metrics, _ = benchmark_backend(pt_path, "onnx", frames, baseline_dets=baseline_dets)
    ov_metrics, _ = benchmark_backend(pt_path, "openvino", frames, baseline_dets=baseline_dets)

    report = {
        "hardware": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_cores_logical": psutil.cpu_count(logical=True),
            "cpu_cores_physical": psutil.cpu_count(logical=False),
            "ram_total_gb": round(psutil.virtual_memory().total / (1024**3), 2),
            "openvino_devices": ov_devices,
        },
        "test_input": {
            "video": str(args.video),
            "frames": len(frames),
            "resolution": f"{frames[0].shape[1]}x{frames[0].shape[0]}",
            "imgsz": 640,
            "classes": [0],
            "tracker": "bytetrack.yaml",
        },
        "exports": exports,
        "results": {
            "pytorch": pt_metrics,
            "onnx": onnx_metrics,
            "openvino": ov_metrics,
        },
    }

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
