import json
import statistics
import time
from pathlib import Path
import cv2
from ultralytics import YOLO

IMG_DIR = Path("data/datasets/coco128/images/train2017")
LBL_DIR = Path("data/datasets/coco128/labels/train2017")

imgs = {p.stem: p for p in IMG_DIR.glob("*.jpg")}
lbls = {p.stem: p for p in LBL_DIR.glob("*.txt")}
paired = sorted(set(imgs.keys()) & set(lbls.keys()))  # 126 strictly paired images

m = YOLO("models/person-detector.pt", task="detect")
m.predict(cv2.imread(str(imgs[paired[0]])), classes=[0], conf=0.25, verbose=False)

inf_lats = []
e2e_lats = []
abs_errs = []
gt_total = 0
for st in paired:
    t_e2e = time.perf_counter()
    im = cv2.imread(str(imgs[st]))
    h, w = im.shape[:2]
    gt_cnt = sum(1 for l in lbls[st].read_text(encoding="utf-8").splitlines() if l.strip().startswith("0 "))
    gt_total += gt_cnt
    t_inf = time.perf_counter()
    res = m.predict(im, classes=[0], conf=0.25, verbose=False)
    inf_lats.append((time.perf_counter() - t_inf) * 1000.0)
    e2e_lats.append((time.perf_counter() - t_e2e) * 1000.0)
    pred_cnt = len(res[0].boxes) if res and res[0].boxes is not None else 0
    abs_errs.append(abs(pred_cnt - gt_cnt))

out = {
    "paired_images": len(paired),
    "unmatched_images_excluded": sorted(set(imgs.keys()) - set(lbls.keys())),
    "unmatched_labels_excluded": sorted(set(lbls.keys()) - set(imgs.keys())),
    "gt_person_boxes_paired": gt_total,
    "counting_mae_paired_126": round(statistics.mean(abs_errs), 4),
    "inf_mean_ms": round(statistics.mean(inf_lats), 2),
    "inf_fps": round(1000.0 / statistics.mean(inf_lats), 2),
    "e2e_mean_ms": round(statistics.mean(e2e_lats), 2),
    "e2e_fps": round(1000.0 / statistics.mean(e2e_lats), 2),
}
Path("experiments/stage9/stage9_1_coco126_audit.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
print(json.dumps(out, indent=2))
