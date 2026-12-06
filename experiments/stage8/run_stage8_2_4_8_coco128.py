import csv
import json
import math
import os
import statistics
import time
from pathlib import Path
import cv2
import numpy as np
import psutil
from ultralytics import YOLO

DATA_ROOT = Path("data/datasets/coco128")
IMG_DIR = DATA_ROOT / "images/train2017"
LBL_DIR = DATA_ROOT / "labels/train2017"
OUT_DIR = Path("experiments/stage8")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def load_gt_boxes_xyxy(lbl_path: Path, w: int, h: int) -> list[list[float]]:
    if not lbl_path.exists():
        return []
    boxes = []
    for line in lbl_path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) >= 5 and parts[0] == "0":
            xc, yc, bw, bh = map(float, parts[1:5])
            x1 = (xc - bw * 0.5) * w
            y1 = (yc - bh * 0.5) * h
            x2 = (xc + bw * 0.5) * w
            y2 = (yc + bh * 0.5) * h
            boxes.append([x1, y1, x2, y2])
    return boxes


def iou_xyxy(a: list[float], b: list[float]) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    ua = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    ub = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / max(1e-9, ua + ub - inter)


def compute_ap(recalls: list[float], precisions: list[float]) -> float:
    if not recalls:
        return 0.0
    mrec = [0.0] + recalls + [1.0]
    mpre = [0.0] + precisions + [0.0]
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    ap = 0.0
    for i in range(1, len(mrec)):
        if mrec[i] != mrec[i - 1]:
            ap += (mrec[i] - mrec[i - 1]) * mpre[i]
    return ap


def eval_model(model_path: str, label: str, conf: float = 0.25) -> dict:
    proc = psutil.Process(os.getpid())
    rss0 = proc.memory_info().rss / (1024 * 1024)
    t_load = time.perf_counter()
    model = YOLO(model_path, task="detect")
    load_ms = round((time.perf_counter() - t_load) * 1000.0, 2)

    img_paths = sorted(IMG_DIR.glob("*.jpg"))
    # Warmup on first image
    first_img = cv2.imread(str(img_paths[0]))
    model.predict(first_img, classes=[0], conf=conf, verbose=False)

    all_preds = []  # (img_idx, conf, [x1,y1,x2,y2])
    gt_by_img = {}
    lats = []
    count_rows = []
    density_buckets = {"empty_0": [], "low_1_3": [], "medium_4plus": []}

    for idx, ip in enumerate(img_paths):
        im = cv2.imread(str(ip))
        h, w = im.shape[:2]
        gt = load_gt_boxes_xyxy(LBL_DIR / f"{ip.stem}.txt", w, h)
        gt_by_img[idx] = gt

        t0 = time.perf_counter()
        res = model.predict(im, classes=[0], conf=conf, verbose=False)
        lats.append((time.perf_counter() - t0) * 1000.0)

        preds_img = []
        if res and res[0].boxes is not None and len(res[0].boxes) > 0:
            xyxy = res[0].boxes.xyxy.cpu().tolist()
            confs = res[0].boxes.conf.cpu().tolist()
            for b, c in zip(xyxy, confs):
                preds_img.append((float(c), [float(v) for v in b]))
                all_preds.append((idx, float(c), [float(v) for v in b]))

        err = len(preds_img) - len(gt)
        count_rows.append({"image": ip.name, "gt_count": len(gt), "pred_count": len(preds_img), "abs_error": abs(err), "signed_error": err})
        if len(gt) == 0:
            density_buckets["empty_0"].append(idx)
        elif len(gt) <= 3:
            density_buckets["low_1_3"].append(idx)
        else:
            density_buckets["medium_4plus"].append(idx)

    rss1 = proc.memory_info().rss / (1024 * 1024)
    total_gt = sum(len(v) for v in gt_by_img.values())
    all_preds.sort(key=lambda x: -x[1])

    def metrics_at_iou(iou_thresh: float, subset_indices: set[int] | None = None) -> dict:
        matched = {}
        tp_list, fp_list = [], []
        sub_gt = 0
        for k, g in gt_by_img.items():
            if subset_indices is None or k in subset_indices:
                sub_gt += len(g)
                matched[k] = [False] * len(g)
        tps = 0
        fps = 0
        recalls, precisions = [], []
        for idx, c, pb in all_preds:
            if subset_indices is not None and idx not in subset_indices:
                continue
            gts = gt_by_img[idx]
            best_iou, best_j = 0.0, -1
            for j, gb in enumerate(gts):
                if matched[idx][j]:
                    continue
                v = iou_xyxy(pb, gb)
                if v > best_iou:
                    best_iou, best_j = v, j
            if best_iou >= iou_thresh and best_j >= 0:
                matched[idx][best_j] = True
                tps += 1
                tp_list.append(1)
                fp_list.append(0)
            else:
                fps += 1
                tp_list.append(0)
                fp_list.append(1)
            recalls.append(tps / max(1, sub_gt))
            precisions.append(tps / max(1, tps + fps))

        fns = sub_gt - tps
        prec = tps / max(1, tps + fps)
        rec = tps / max(1, sub_gt)
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        ap = compute_ap(recalls, precisions) if sub_gt > 0 else None
        return {
            "gt_persons": sub_gt,
            "tp": tps,
            "fp": fps,
            "fn": fns,
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
            "ap": round(ap, 4) if ap is not None else None,
        }

    m50 = metrics_at_iou(0.50)
    aps = [metrics_at_iou(round(0.50 + 0.05 * k, 2))["ap"] for k in range(10)]
    map50_95 = round(sum(a for a in aps if a is not None) / 10.0, 4)

    by_density = {}
    for bname, idxs in density_buckets.items():
        by_density[bname] = {"images": len(idxs), **metrics_at_iou(0.50, set(idxs))}

    abs_errs = [r["abs_error"] for r in count_rows]
    signed_errs = [r["signed_error"] for r in count_rows]
    s_lat = sorted(lats)

    return {
        "label": label,
        "model_path": model_path,
        "dataset": "COCO128 (train2017, 128 images, 62 person-positive, 261 GT person boxes)",
        "conf": conf,
        "load_ms": load_ms,
        "rss_delta_mb": round(rss1 - rss0, 2),
        "latency_mean_ms": round(statistics.mean(lats), 2),
        "latency_std_ms": round(statistics.stdev(lats), 2),
        "latency_p50_ms": round(statistics.median(lats), 2),
        "latency_p95_ms": round(s_lat[min(len(s_lat) - 1, int(0.95 * len(s_lat)))], 2),
        "latency_p99_ms": round(s_lat[min(len(s_lat) - 1, int(0.99 * len(s_lat)))], 2),
        "fps": round(1000.0 / statistics.mean(lats), 2),
        "detection_iou50": m50,
        "map50_95": map50_95,
        "by_density_iou50": by_density,
        "counting_gt": {
            "mae": round(statistics.mean(abs_errs), 3),
            "rmse": round(math.sqrt(sum(e * e for e in abs_errs) / len(abs_errs)), 3),
            "bias_mean_signed_err": round(statistics.mean(signed_errs), 3),
            "exact_match_pct": round(100.0 * sum(1 for e in abs_errs if e == 0) / len(abs_errs), 1),
        },
        "per_image_counts": count_rows,
    }


pt_res = eval_model("models/person-detector.pt", "YOLOv8n-PyTorch")
onnx_res = eval_model("models/person-detector.onnx", "YOLOv8n-ONNX")

with open(OUT_DIR / "stage8_coco128_per_image_pt.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["image", "gt_count", "pred_count", "abs_error", "signed_error"])
    w.writeheader()
    w.writerows(pt_res.pop("per_image_counts"))
onnx_res.pop("per_image_counts")

out = {"pytorch": pt_res, "onnx": onnx_res}
(OUT_DIR / "stage8_2_4_8_coco128_results.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print(json.dumps(out, indent=2))
