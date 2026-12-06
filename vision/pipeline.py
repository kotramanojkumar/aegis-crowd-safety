"""OpenCV capture + YOLO/ByteTrack person detection & tracking worker."""
from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from typing import Callable

from .analytics import (
    AlertRuleConfig,
    AlertViolation,
    CrowdAnalyticsEngine,
    TripwireConfig,
    TripwireMetrics,
    ZoneConfig,
    ZoneMetrics,
)
from .atzri import ATZRIEngine, EnvironmentSignal
from .media_buffer import FrameRingBuffer
from .motion import PerZoneMotionAnalyzer
from .scheduler import get_scheduler

logger = logging.getLogger("crowdsafety.vision.pipeline")

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_PATH = os.getenv("CS_MODEL_PATH", str(ROOT / "models" / "person-detector.pt"))
SUPPORTED_INFERENCE_BACKENDS = ("pytorch", "onnx", "openvino")


@dataclass
class TrackedPerson:
    track_id: int
    bbox: tuple[int, int, int, int]  # x1, y1, x2, y2
    confidence: float


@dataclass
class CameraMetrics:
    fps: float = 0.0
    inference_ms: float = 0.0
    p95_inference_ms: float = 0.0
    tracks_count: int = 0
    dropped_frames: int = 0
    adaptive_skipped_frames: int = 0
    capture_failed_frames: int = 0
    stale_frames_dropped: int = 0
    queue_overflow_drops: int = 0
    scheduler_timeouts: int = 0
    queue_depth: int = 0
    degraded_processing: bool = False
    last_inference_at: str = ""
    blur_score: float = 0.0
    status: str = "offline"
    last_error: str = ""
    tracks: list[TrackedPerson] = field(default_factory=list)
    zones: list[ZoneMetrics] = field(default_factory=list)
    tripwires: list[TripwireMetrics] = field(default_factory=list)


class PersonTracker:
    """Thread-local YOLO + ByteTrack wrapper (class 0 = person) with configurable backend & PyTorch fallback."""

    def __init__(self, model_path: str = DEFAULT_MODEL_PATH, backend: str | None = None) -> None:
        self.model_path = model_path
        req = (backend if backend is not None else os.getenv("CS_INFERENCE_BACKEND", "pytorch")).strip().lower()
        self.requested_backend = req if req in SUPPORTED_INFERENCE_BACKENDS else "pytorch"
        self.active_backend = "none"
        self.last_error = ""
        self._model = None
        self._onnx_session = None
        self._onnx_input_name = ""
        self._load_attempted = False
        self._hog = None
        self._mog = None
        self._fallback_tracks: dict[int, tuple[float, float, int]] = {}
        self._next_fallback_id = 1

    def _init_lightweight_fallback(self) -> None:
        self._mog = cv2.createBackgroundSubtractorMOG2(history=120, varThreshold=32, detectShadows=False)
        if hasattr(cv2, "HOGDescriptor"):
            try:
                hog = cv2.HOGDescriptor()
                hog.setSVMDetector(cv2.HOGDescriptor_getDefaultPeopleDetector())
                self._hog = hog
            except Exception:
                self._hog = None
        self.active_backend = "opencv_fallback"

    @staticmethod
    def _box_iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
        ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
        ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
        iw, ih = max(0, ix2 - ix1), max(0, iy2 - iy1)
        inter = iw * ih
        if inter <= 0:
            return 0.0
        area_a = max(1, (a[2] - a[0]) * (a[3] - a[1]))
        area_b = max(1, (b[2] - b[0]) * (b[3] - b[1]))
        return inter / float(area_a + area_b - inter)

    def _assign_centroid_tracks(
        self, boxes_with_conf: list[tuple[int, int, int, int, float]], frame_w: int
    ) -> list[TrackedPerson]:
        max_dist = max(40.0, 0.08 * frame_w)
        used_ids: set[int] = set()
        people: list[TrackedPerson] = []
        for ox1, oy1, ox2, oy2, conf in boxes_with_conf:
            cx, cy = (ox1 + ox2) * 0.5, (oy1 + oy2) * 0.5
            best_id = None
            best_d = max_dist
            for tid, (px, py, _) in self._fallback_tracks.items():
                if tid in used_ids:
                    continue
                d = ((cx - px) ** 2 + (cy - py) ** 2) ** 0.5
                if d < best_d:
                    best_d = d
                    best_id = tid
            if best_id is None:
                best_id = self._next_fallback_id
                self._next_fallback_id += 1
            used_ids.add(best_id)
            self._fallback_tracks[best_id] = (cx, cy, 0)
            people.append(TrackedPerson(track_id=best_id, bbox=(ox1, oy1, ox2, oy2), confidence=conf))

        stale = []
        for tid, (px, py, missed) in list(self._fallback_tracks.items()):
            if tid not in used_ids:
                if missed >= 15:
                    stale.append(tid)
                else:
                    self._fallback_tracks[tid] = (px, py, missed + 1)
        for tid in stale:
            del self._fallback_tracks[tid]
        return people

    def _detect_onnx_direct(self, frame: np.ndarray, conf_thresh: float = 0.25) -> list[TrackedPerson]:
        if self._onnx_session is None:
            return []
        h, w = frame.shape[:2]
        scale = min(640.0 / max(1, w), 640.0 / max(1, h))
        nw, nh = int(round(w * scale)), int(round(h * scale))
        pad_w, pad_h = (640 - nw) // 2, (640 - nh) // 2
        resized = cv2.resize(frame, (nw, nh))
        canvas = np.full((640, 640, 3), 114, dtype=np.uint8)
        canvas[pad_h : pad_h + nh, pad_w : pad_w + nw] = resized
        blob = np.transpose(canvas[:, :, ::-1].astype(np.float32) / 255.0, (2, 0, 1))[None, ...]

        preds = self._onnx_session.run(None, {self._onnx_input_name: blob})[0][0].T
        person_scores = preds[:, 4]
        mask = person_scores >= conf_thresh
        if not np.any(mask):
            return self._assign_centroid_tracks([], w)

        boxes_xywh = preds[mask, :4]
        scores = person_scores[mask]
        nms_boxes: list[list[int]] = []
        for cx, cy, bw, bh in boxes_xywh:
            x1 = (cx - bw * 0.5 - pad_w) / scale
            y1 = (cy - bh * 0.5 - pad_h) / scale
            nms_boxes.append([int(x1), int(y1), int(bw / scale), int(bh / scale)])

        idxs = cv2.dnn.NMSBoxes(nms_boxes, scores.tolist(), conf_thresh, 0.45)
        detections: list[tuple[int, int, int, int, float]] = []
        if len(idxs) > 0:
            for idx in np.asarray(idxs).flatten().tolist():
                bx, by, bw_i, bh_i = nms_boxes[idx]
                x1 = max(0, bx)
                y1 = max(0, by)
                x2 = min(w, bx + bw_i)
                y2 = min(h, by + bh_i)
                if x2 > x1 and y2 > y1:
                    detections.append((x1, y1, x2, y2, float(scores[idx])))
        return self._assign_centroid_tracks(detections, w)

    def _detect_lightweight(self, frame: np.ndarray) -> list[TrackedPerson]:
        if self._mog is None and self._hog is None:
            return []
        h, w = frame.shape[:2]
        scale = min(1.0, 480.0 / max(1, w))
        small = cv2.resize(frame, (int(w * scale), int(h * scale))) if scale < 1.0 else frame
        sh, sw = small.shape[:2]
        frame_area = float(max(1, sh * sw))

        candidates: list[tuple[int, int, int, int, float]] = []
        if self._hog is not None:
            rects, _ = self._hog.detectMultiScale(small, winStride=(8, 8), padding=(8, 8), scale=1.05)
            for (rx, ry, rw, rh) in rects:
                candidates.append((int(rx), int(ry), int(rx + rw), int(ry + rh), 0.72))
        elif self._mog is not None:
            fg = self._mog.apply(small)
            _, bw = cv2.threshold(fg, 200, 255, cv2.THRESH_BINARY)
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
            bw = cv2.morphologyEx(bw, cv2.MORPH_OPEN, kernel)
            bw = cv2.dilate(bw, None, iterations=2)
            cnts, _ = cv2.findContours(bw, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for c in cnts:
                area = cv2.contourArea(c)
                if area < 250 or area > frame_area * 0.35:
                    continue
                bx, by, bw_box, bh_box = cv2.boundingRect(c)
                if bh_box <= bw_box * 1.1:
                    continue
                candidates.append((bx, by, bx + bw_box, by + bh_box, 0.55))

        candidates.sort(key=lambda item: item[4], reverse=True)
        kept: list[tuple[int, int, int, int, float]] = []
        for cand in candidates:
            cbox = cand[:4]
            if any(self._box_iou(cbox, k[:4]) >= 0.35 for k in kept):
                continue
            kept.append(cand)

        inv = 1.0 / scale
        scaled = [(int(x1 * inv), int(y1 * inv), int(x2 * inv), int(y2 * inv), conf) for x1, y1, x2, y2, conf in kept]
        return self._assign_centroid_tracks(scaled, w)

    @staticmethod
    def resolve_backend_path(pt_path: Path, backend: str) -> Path:
        if backend == "onnx":
            return pt_path.with_suffix(".onnx")
        if backend == "openvino":
            return pt_path.parent / f"{pt_path.stem}_openvino_model"
        return pt_path

    def _load_backend(self, pt_path: Path, backend: str) -> bool:
        target = self.resolve_backend_path(pt_path, backend)
        if not target.exists():
            self.last_error = f"Artifact for backend '{backend}' not found at {target}"
            return False
        if backend == "onnx":
            import onnxruntime as ort

            opts = ort.SessionOptions()
            opts.intra_op_num_threads = 1
            opts.inter_op_num_threads = 1
            opts.enable_mem_pattern = False
            opts.enable_cpu_mem_arena = False
            self._onnx_session = ort.InferenceSession(str(target), sess_options=opts, providers=["CPUExecutionProvider"])
            self._onnx_input_name = self._onnx_session.get_inputs()[0].name
            self.active_backend = "onnx"
            self.last_error = ""
            logger.info("Loaded ONNX Runtime YOLO model directly from %s", target)
            return True
        if backend == "openvino":
            import openvino  # noqa: F401

        from ultralytics import YOLO

        self._model = YOLO(str(target), task="detect") if backend != "pytorch" else YOLO(str(target))
        self.active_backend = backend
        self.last_error = ""
        logger.info("Loaded YOLO model (%s) from %s", backend, target)
        return True

    def _ensure_model(self) -> None:
        if self._load_attempted:
            return
        self._load_attempted = True
        pt_path = Path(self.model_path)

        if self.requested_backend != "pytorch":
            try:
                if self._load_backend(pt_path, self.requested_backend):
                    return
                logger.warning("Requested backend '%s' unavailable (%s); falling back to pytorch", self.requested_backend, self.last_error)
            except Exception as exc:
                self.last_error = str(exc)
                logger.warning("Requested backend '%s' failed (%s); falling back to pytorch", self.requested_backend, exc)

        if not pt_path.exists():
            try:
                if self._load_backend(pt_path, "onnx"):
                    return
            except Exception as exc:
                logger.warning("ONNX fallback failed (%s); falling back to OpenCV", exc)
            self.last_error = f"Model weights not found at {pt_path}; using OpenCV fallback"
            self._init_lightweight_fallback()
            logger.warning("Model weights not found at %s; running OpenCV lightweight fallback", pt_path)
            return
        try:
            self._load_backend(pt_path, "pytorch")
        except Exception as exc:
            logger.exception("Failed to load PyTorch YOLO model: %s", exc)
            self._model = None
            self.last_error = str(exc)
            self._init_lightweight_fallback()

    def detect_and_track(self, frame: np.ndarray) -> list[TrackedPerson]:
        self._ensure_model()
        if self._onnx_session is not None:
            return self._detect_onnx_direct(frame)
        if self._model is None:
            if self.active_backend == "opencv_fallback":
                return self._detect_lightweight(frame)
            return []
        try:
            results = self._model.track(
                frame,
                persist=True,
                classes=[0],
                tracker="bytetrack.yaml",
                verbose=False,
            )
            people: list[TrackedPerson] = []
            if not results:
                return people
            boxes = results[0].boxes
            if boxes is None:
                return people
            xyxy = boxes.xyxy.cpu().numpy() if hasattr(boxes.xyxy, "cpu") else np.asarray(boxes.xyxy)
            confs = boxes.conf.cpu().numpy() if hasattr(boxes.conf, "cpu") else np.asarray(boxes.conf)
            ids = (
                boxes.id.int().cpu().tolist()
                if boxes.id is not None and hasattr(boxes.id, "int")
                else list(range(1, len(xyxy) + 1))
            )
            for box, conf, tid in zip(xyxy, confs, ids):
                x1, y1, x2, y2 = [int(v) for v in box[:4]]
                people.append(TrackedPerson(track_id=int(tid), bbox=(x1, y1, x2, y2), confidence=float(conf)))
            return people
        except Exception as exc:
            logger.warning("Tracking error: %s", exc)
            return []


def draw_overlays(
    frame: np.ndarray,
    tracks: list[TrackedPerson],
    *,
    show_boxes: bool = True,
    blur_faces: bool = False,
    zones: list[ZoneConfig] | None = None,
    zone_metrics: list[ZoneMetrics] | None = None,
    tripwires: list[TripwireConfig] | None = None,
    tripwire_metrics: list[TripwireMetrics] | None = None,
    show_zones: bool = True,
) -> np.ndarray:
    out = frame.copy()
    h_img, w_img = out.shape[:2]
    if blur_faces:
        for p in tracks:
            x1, y1, x2, y2 = p.bbox
            h = max(1, y2 - y1)
            head_y2 = max(y1 + 1, y1 + int(h * 0.35))
            hx1, hx2 = max(0, x1), min(w_img, x2)
            hy1, hy2 = max(0, y1), min(h_img, head_y2)
            if hx2 > hx1 and hy2 > hy1:
                roi = out[hy1:hy2, hx1:hx2]
                out[hy1:hy2, hx1:hx2] = cv2.GaussianBlur(roi, (23, 23), 15)

    if show_zones and zones:
        zm_map = {z.zone_id: z for z in (zone_metrics or [])}
        for z in zones:
            if not z.active or len(z.polygon_norm) < 3:
                continue
            pts = np.array([[int(px * w_img), int(py * h_img)] for px, py in z.polygon_norm], dtype=np.int32)
            zm = zm_map.get(z.id)
            color = (239, 68, 68) if (zm and zm.atzri_level in ("HIGH", "CRITICAL")) else (245, 158, 11) if (zm and zm.atzri_level == "MODERATE") else (56, 189, 248)
            cv2.polylines(out, [pts], True, color, 2)
            label = f"{z.name}: {zm.occupancy if zm else 0}"
            if zm and zm.density_sqm is not None:
                label += f" ({zm.density_sqm:.2f}/m2)"
            if zm:
                label += f" [R:{zm.atzri_score:.0f} {zm.atzri_level}]"
            cv2.putText(out, label, (pts[0][0], max(18, pts[0][1] - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1, cv2.LINE_AA)

    if show_zones and tripwires:
        tm_map = {t.tripwire_id: t for t in (tripwire_metrics or [])}
        for tw in tripwires:
            if not tw.active or len(tw.line_norm) != 2:
                continue
            p1 = (int(tw.line_norm[0][0] * w_img), int(tw.line_norm[0][1] * h_img))
            p2 = (int(tw.line_norm[1][0] * w_img), int(tw.line_norm[1][1] * h_img))
            cv2.line(out, p1, p2, (250, 204, 21), 2)
            tm = tm_map.get(tw.id)
            tlabel = f"{tw.name} IN:{tm.entries if tm else 0} OUT:{tm.exits if tm else 0}"
            cv2.putText(out, tlabel, (p1[0], max(18, p1[1] - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (250, 204, 21), 1, cv2.LINE_AA)

    if show_boxes:
        for p in tracks:
            x1, y1, x2, y2 = p.bbox
            cv2.rectangle(out, (x1, y1), (x2, y2), (16, 185, 129), 2)
            label = f"ID {p.track_id} {p.confidence:.2f}"
            cv2.rectangle(out, (x1, max(0, y1 - 20)), (min(w_img, x1 + 115), y1), (16, 185, 129), -1)
            cv2.putText(out, label, (x1 + 4, max(14, y1 - 5)), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (15, 23, 42), 1, cv2.LINE_AA)
    return out


def _backend_candidates(preferred: str | None = None) -> list[tuple[str, int | None]]:
    if os.name != "nt":
        return [("default", None)]
    mapping: dict[str, int | None] = {
        "dshow": getattr(cv2, "CAP_DSHOW", 700),
        "msmf": getattr(cv2, "CAP_MSMF", 1400),
        "default": None,
    }
    order = ["dshow", "msmf", "default"]
    if preferred and preferred in mapping:
        order = [preferred] + [b for b in order if b != preferred]
    return [(name, mapping[name]) for name in order]


def probe_usb_devices(max_index: int = 9) -> list[dict]:
    """Probe local video device indices 0..max_index using DSHOW -> MSMF -> default on Windows."""
    found: list[dict] = []
    for idx in range(max_index + 1):
        for bname, bflag in _backend_candidates():
            cap = None
            try:
                cap = cv2.VideoCapture(idx, bflag) if bflag is not None else cv2.VideoCapture(idx)
                if not cap.isOpened():
                    continue
                ok, frame = cap.read()
                if ok and frame is not None:
                    h, w = frame.shape[:2]
                    found.append(
                        {
                            "index": idx,
                            "name": f"USB Camera {idx}",
                            "backend": bname,
                            "width": int(w),
                            "height": int(h),
                            "status": "ready",
                        }
                    )
                    break
            except Exception:
                continue
            finally:
                if cap is not None:
                    cap.release()
    return found


def open_capture(source_type: str, source_uri: str, preferred_backend: str | None = None) -> tuple[cv2.VideoCapture, str]:
    if source_type == "webcam":
        idx = int(source_uri) if source_uri.isdigit() else 0
        for bname, bflag in _backend_candidates(preferred_backend):
            cap = None
            try:
                cap = cv2.VideoCapture(idx, bflag) if bflag is not None else cv2.VideoCapture(idx)
                if cap.isOpened():
                    # Best-effort MJPG + resolution; some Windows drivers throw cv2.error on cap.set
                    for prop, val in (
                        (cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG")),
                        (cv2.CAP_PROP_FRAME_WIDTH, 640),
                        (cv2.CAP_PROP_FRAME_HEIGHT, 480),
                    ):
                        try:
                            cap.set(prop, val)
                        except cv2.error:
                            pass
                    return cap, bname
            except Exception:
                pass
            if cap is not None:
                cap.release()
        return cv2.VideoCapture(idx), "default"
    if source_type in ("rtsp", "http") or source_uri.lower().startswith(("rtsp://", "http://", "https://")):
        open_timeout_ms = int(os.getenv("CS_STREAM_OPEN_TIMEOUT_MS", "1500"))
        read_timeout_ms = int(os.getenv("CS_STREAM_READ_TIMEOUT_MS", "1500"))
        try:
            cap = cv2.VideoCapture(
                source_uri,
                cv2.CAP_FFMPEG,
                [
                    cv2.CAP_PROP_OPEN_TIMEOUT_MSEC,
                    open_timeout_ms,
                    cv2.CAP_PROP_READ_TIMEOUT_MSEC,
                    read_timeout_ms,
                ],
            )
            return cap, "ffmpeg"
        except (cv2.error, TypeError):
            pass
    return cv2.VideoCapture(source_uri), "default"


IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def _is_image_source(source_type: str, source_uri: str) -> bool:
    return source_type == "file" and Path(source_uri).suffix.lower() in IMAGE_EXTS


def test_source_connection(source_type: str, source_uri: str) -> tuple[bool, dict]:
    t0 = time.perf_counter()
    if _is_image_source(source_type, source_uri):
        frame = cv2.imread(source_uri)
        if frame is None:
            return False, {"error": "Unable to read uploaded photo file."}
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        brightness = round(float(gray.mean()), 1)
        blur_score = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1)
        if blur_score < 25.0:
            suitability = "blurry"
        elif brightness < 40.0:
            suitability = "low_light"
        elif w >= 640 and brightness <= 220.0:
            suitability = "good"
        else:
            suitability = "fair"
        return True, {
            "width": w,
            "height": h,
            "latency_ms": latency_ms,
            "brightness": brightness,
            "blur_score": blur_score,
            "suitability": suitability,
            "backend": "image",
        }

    cap, bname = open_capture(source_type, source_uri)
    try:
        if not cap.isOpened():
            hint = "Device may be disconnected or in use by another app." if source_type == "webcam" else f"Unable to open {source_type} source."
            return False, {"error": hint}
        ok, frame = cap.read()
        if not ok or frame is None:
            hint = "USB camera opened but delivered no frame (may be in use by another app)." if source_type == "webcam" else "Opened source but failed to read a frame."
            return False, {"error": hint}
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        brightness = round(float(gray.mean()), 1)
        blur_score = round(float(cv2.Laplacian(gray, cv2.CV_64F).var()), 1)
        if blur_score < 25.0:
            suitability = "blurry"
        elif brightness < 40.0:
            suitability = "low_light"
        elif w >= 640 and brightness <= 220.0:
            suitability = "good"
        else:
            suitability = "fair"
        return True, {
            "width": w,
            "height": h,
            "latency_ms": latency_ms,
            "brightness": brightness,
            "blur_score": blur_score,
            "suitability": suitability,
            "backend": bname,
        }
    finally:
        cap.release()


def _apply_atzri_to_zones(
    frame: np.ndarray,
    tracks: list[TrackedPerson],
    zones: list[ZoneConfig],
    zm: list[ZoneMetrics],
    motion_analyzer: PerZoneMotionAnalyzer,
    atzri: ATZRIEngine,
    env_provider: Callable[[], EnvironmentSignal] | None,
) -> None:
    if not zm:
        return
    motion_map = motion_analyzer.analyze(frame, zones)
    z_cfg_map = {z.id: z for z in zones}
    rel = round(sum(p.confidence for p in tracks) / len(tracks), 2) if tracks else 0.85
    env_sig = env_provider() if env_provider else None
    for z_m in zm:
        mot = motion_map.get(z_m.zone_id)
        zc = z_cfg_map.get(z_m.zone_id)
        if mot:
            z_m.motion_magnitude = mot.motion_magnitude
            z_m.flow_inconsistency = mot.flow_inconsistency
        if zc:
            az = atzri.assess_zone(
                zone_id=zc.id,
                zone_name=zc.name,
                zone_type=zc.zone_type,
                occupancy=z_m.occupancy,
                max_occupancy=zc.max_occupancy,
                density_sqm=z_m.density_sqm,
                density_limit=zc.density_limit,
                motion_anomaly=mot.motion_anomaly if mot else 0.0,
                flow_inconsistency=mot.flow_inconsistency if mot else 0.0,
                reliability=rel,
                environment=env_sig,
            )
            z_m.atzri_score = az.score
            z_m.atzri_level = az.level
            z_m.atzri_trend = az.trend
            z_m.atzri_reasons = az.reasons
            z_m.atzri_components = az.components
            z_m.camera_score = az.camera_score
            z_m.env_contribution = az.env_contribution
            z_m.env_status = az.env_status
            z_m.env_quality = az.env_quality
            z_m.env_source = az.env_source
            z_m.env_timestamp = az.env_timestamp
            z_m.reliability = az.reliability


class CameraStreamWorker:
    """Background capture + YOLO/ByteTrack worker for a single camera."""

    def __init__(
        self,
        camera_id: str,
        source_type: str,
        source_uri: str,
        model_path: str = DEFAULT_MODEL_PATH,
        media_dir: str = "data/media",
        on_alert: Callable[[str, AlertViolation, str, str], None] | None = None,
        env_provider: Callable[[], EnvironmentSignal] | None = None,
    ) -> None:
        self.camera_id = camera_id
        self.source_type = source_type
        self.source_uri = source_uri
        self.media_dir = media_dir
        self.on_alert = on_alert
        self.env_provider = env_provider
        self.tracker = PersonTracker(model_path=model_path)
        self.analytics = CrowdAnalyticsEngine()
        self.motion_analyzer = PerZoneMotionAnalyzer()
        self.atzri = ATZRIEngine()
        self.ring = FrameRingBuffer(maxlen=4)
        self.metrics = CameraMetrics(status="connecting")
        self._lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._raw_frame: np.ndarray | None = None
        self._tracks: list[TrackedPerson] = []
        self._zones: list[ZoneConfig] = []
        self._tripwires: list[TripwireConfig] = []
        self._rules: list[AlertRuleConfig] = []
        self._zone_metrics: list[ZoneMetrics] = []
        self._tripwire_metrics: list[TripwireMetrics] = []

    def update_geometry(
        self,
        zones: list[ZoneConfig],
        tripwires: list[TripwireConfig],
        rules: list[AlertRuleConfig] | None = None,
    ) -> None:
        with self._lock:
            self._zones = list(zones)
            self._tripwires = list(tripwires)
            if rules is not None:
                self._rules = list(rules)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name=f"cam-{self.camera_id[:8]}", daemon=True)
        self._thread.start()

    def _reset_tracking_state(self) -> None:
        with self._lock:
            self._tracks = []
            self._zone_metrics = []
        self.metrics.status = "offline"
        self.metrics.fps = 0.0
        self.metrics.tracks_count = 0
        self.metrics.tracks = []
        self.metrics.zones = []

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self.ring.clear()
        with self._lock:
            self._raw_frame = None
        get_scheduler().unregister(self.camera_id)
        self._reset_tracking_state()

    def get_jpeg(self, *, show_boxes: bool = True, blur_faces: bool = False, show_zones: bool = True) -> bytes | None:
        with self._lock:
            if self._raw_frame is None:
                return None
            frame = self._raw_frame.copy()
            tracks = list(self._tracks)
            zones = list(self._zones)
            zm = list(self._zone_metrics)
            tripwires = list(self._tripwires)
            tm = list(self._tripwire_metrics)
        rendered = draw_overlays(
            frame,
            tracks,
            show_boxes=show_boxes,
            blur_faces=blur_faces,
            zones=zones,
            zone_metrics=zm,
            tripwires=tripwires,
            tripwire_metrics=tm,
            show_zones=show_zones,
        )
        ok, buf = cv2.imencode(".jpg", rendered, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        return buf.tobytes() if ok else None

    def _run(self) -> None:
        preferred_backend: str | None = None
        while not self._stop.is_set():
            is_image = _is_image_source(self.source_type, self.source_uri)
            static_frame = cv2.imread(self.source_uri) if is_image else None
            cap: cv2.VideoCapture | None = None
            if is_image:
                if static_frame is None:
                    self._reset_tracking_state()
                    self.metrics.last_error = "Failed to open photo; retrying..."
                    self._stop.wait(2.0)
                    continue
            else:
                cap, bname = open_capture(self.source_type, self.source_uri, preferred_backend=preferred_backend)
                if not cap.isOpened():
                    self._reset_tracking_state()
                    self.metrics.last_error = (
                        "USB camera disconnected or in use by another app; retrying..."
                        if self.source_type == "webcam"
                        else "Failed to open stream; retrying..."
                    )
                    cap.release()
                    self._stop.wait(2.0)
                    continue
                preferred_backend = bname

            self.metrics.status = "online"
            self.metrics.last_error = ""
            fps_counter = 0
            fps_t0 = time.perf_counter()
            last_good_ts = time.monotonic()
            frame_idx = 0
            scheduler = get_scheduler()
            scheduler.register(self.camera_id)

            try:
                while not self._stop.is_set():
                    if is_image and static_frame is not None:
                        frame = static_frame.copy()
                        ok = True
                        time.sleep(0.2)
                    else:
                        assert cap is not None
                        ok, frame = cap.read()
                        if not ok or frame is None:
                            if self.source_type == "file":
                                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                                ok, frame = cap.read()
                            if not ok or frame is None:
                                self.metrics.capture_failed_frames += 1
                                self.metrics.dropped_frames += 1
                                if time.monotonic() - last_good_ts >= 5.0:
                                    self._reset_tracking_state()
                                    self.metrics.last_error = "No frame received in 5 seconds; reconnecting..."
                                    break
                                self.metrics.status = "degraded"
                                self.metrics.last_error = "Waiting for frame..."
                                self._stop.wait(0.2)
                                continue

                    last_good_ts = time.monotonic()
                    frame_idx += 1

                    # Stage 5.1: Bounded adaptive scheduling & priority preservation
                    if any(getattr(zm_i, "atzri_level", "") == "CRITICAL" for zm_i in self._zone_metrics):
                        scheduler.set_priority(self.camera_id, "critical")
                    elif any(getattr(zm_i, "atzri_level", "") == "HIGH" for zm_i in self._zone_metrics):
                        scheduler.set_priority(self.camera_id, "high")
                    else:
                        scheduler.set_priority(self.camera_id, "normal")

                    stride, degraded_mode = scheduler.compute_stride(self.camera_id, mean_inf_ms=self.metrics.inference_ms)
                    self.metrics.degraded_processing = degraded_mode
                    if stride > 1 and (frame_idx % stride) != 0:
                        self.metrics.adaptive_skipped_frames += 1
                        scheduler.mark_adaptive_skipped(self.camera_id)
                        self.ring.push(frame)
                        with self._lock:
                            self._raw_frame = frame
                        self._stop.wait(0.02 if self.source_type != "file" else 0.05)
                        continue

                    scheduler.mark_queue_depth(self.camera_id, 1)
                    acquired = scheduler.acquire_slot(
                        timeout=0.25,
                        camera_id=self.camera_id,
                        stop_event=self._stop,
                    )
                    if not acquired:
                        scheduler.mark_queue_depth(self.camera_id, 0)
                        if self._stop.is_set():
                            break
                        scheduler.mark_queue_overflow(self.camera_id)
                        self.metrics.queue_overflow_drops += 1
                        self.metrics.scheduler_timeouts += 1
                        self.metrics.dropped_frames += 1
                        self.metrics.degraded_processing = True
                        self.ring.push(frame)
                        with self._lock:
                            self._raw_frame = frame
                        self._stop.wait(0.02)
                        continue
                    t_inf = time.perf_counter()
                    try:
                        tracks = self.tracker.detect_and_track(frame)
                    finally:
                        scheduler.release_slot()
                        scheduler.mark_queue_depth(self.camera_id, 0)
                    inf_ms = (time.perf_counter() - t_inf) * 1000.0
                    p95_ms = scheduler.record_inference(self.camera_id, inf_ms)
                    self.metrics.p95_inference_ms = p95_ms
                    self.metrics.last_inference_at = scheduler.summary()["cameras"].get(self.camera_id, {}).get("last_inference_at", "")
                    if frame_idx % 10 == 1:
                        try:
                            from .ai_orchestrator import get_model_registry

                            get_model_registry().record("yolov8-person-baseline", inf_ms)
                        except Exception:
                            pass
                    h_img, w_img = frame.shape[:2]
                    tracks_norm = [
                        (
                            p.track_id,
                            ((p.bbox[0] + p.bbox[2]) * 0.5) / max(1, w_img),
                            p.bbox[3] / max(1, h_img),
                        )
                        for p in tracks
                    ]

                    with self._lock:
                        zones = list(self._zones)
                        tripwires = list(self._tripwires)
                        rules = list(self._rules)
                    zm, tm = self.analytics.evaluate(tracks_norm, zones, tripwires)
                    _apply_atzri_to_zones(
                        frame, tracks, zones, zm, self.motion_analyzer, self.atzri, self.env_provider
                    )
                    violations = self.analytics.evaluate_rules(zm, zones, rules)

                    self.ring.push(frame)
                    if violations and self.on_alert is not None:
                        for v in violations:
                            try:
                                self.on_alert(self.camera_id, v, "", "")
                            except Exception as exc:
                                logger.warning("Alert callback failed: %s", exc)

                    with self._lock:
                        self._raw_frame = frame
                        self._tracks = tracks
                        self._zone_metrics = zm
                        self._tripwire_metrics = tm

                    fps_counter += 1
                    elapsed = time.perf_counter() - fps_t0
                    if elapsed >= 1.0:
                        self.metrics.fps = round(fps_counter / elapsed, 1)
                        fps_counter = 0
                        fps_t0 = time.perf_counter()

                    self.metrics.inference_ms = round(inf_ms, 1)
                    self.metrics.tracks_count = len(tracks)
                    self.metrics.tracks = tracks
                    self.metrics.zones = zm
                    self.metrics.tripwires = tm
                    self.metrics.status = "online"

                    # Pace file playback ~15 FPS; cooperative yield on live streams
                    if self.source_type == "file":
                        time.sleep(0.05)
                    else:
                        time.sleep(0.01)
            finally:
                if cap is not None:
                    cap.release()
            if not self._stop.is_set():
                time.sleep(1.0)


class MobileCameraWorker:
    """In-memory frame-slot worker for paired phone browser cameras."""

    def __init__(
        self,
        camera_id: str,
        model_path: str = DEFAULT_MODEL_PATH,
        media_dir: str = "data/media",
        on_alert: Callable[[str, AlertViolation, str, str], None] | None = None,
        env_provider: Callable[[], EnvironmentSignal] | None = None,
    ) -> None:
        self.camera_id = camera_id
        self.source_type = "mobile"
        self.source_uri = "mobile"
        self.media_dir = media_dir
        self.on_alert = on_alert
        self.env_provider = env_provider
        self.tracker = PersonTracker(model_path=model_path)
        self.analytics = CrowdAnalyticsEngine()
        self.motion_analyzer = PerZoneMotionAnalyzer()
        self.atzri = ATZRIEngine()
        self.ring = FrameRingBuffer(maxlen=4)
        self.metrics = CameraMetrics(status="online")
        self._lock = threading.Lock()
        self._infer_lock = threading.Lock()
        self._raw_frame: np.ndarray | None = None
        self._tracks: list[TrackedPerson] = []
        self._zones: list[ZoneConfig] = []
        self._tripwires: list[TripwireConfig] = []
        self._rules: list[AlertRuleConfig] = []
        self._zone_metrics: list[ZoneMetrics] = []
        self._tripwire_metrics: list[TripwireMetrics] = []
        self._frame_times: list[float] = []
        self._last_frame_mono: float = 0.0

    def _reset_tracking_state(self) -> None:
        with self._lock:
            self._tracks = []
            self._zone_metrics = []
            self.metrics.status = "offline"
            self.metrics.fps = 0.0
            self.metrics.tracks_count = 0
            self.metrics.tracks = []
            self.metrics.zones = []

    def check_staleness(self, timeout_sec: float = 10.0) -> None:
        with self._lock:
            last = self._last_frame_mono
            st = self.metrics.status
        if st == "online" and last > 0 and (time.monotonic() - last) > timeout_sec:
            self._reset_tracking_state()

    def start(self) -> None:
        self.metrics.status = "online"

    def stop(self) -> None:
        self.ring.clear()
        with self._lock:
            self._raw_frame = None
        self._reset_tracking_state()

    def record_stale_drop(self) -> None:
        with self._lock:
            self.metrics.stale_frames_dropped += 1
            self.metrics.dropped_frames += 1

    def update_geometry(
        self,
        zones: list[ZoneConfig],
        tripwires: list[TripwireConfig],
        rules: list[AlertRuleConfig] | None = None,
    ) -> None:
        with self._lock:
            self._zones = list(zones)
            # Handheld mobile cameras are situational_view; tripwires are disabled to prevent drift
            self._tripwires = []
            if rules is not None:
                self._rules = list(rules)

    def push_jpeg(self, jpeg_bytes: bytes) -> None:
        with self._infer_lock:
            arr = np.frombuffer(jpeg_bytes, dtype=np.uint8)
            frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if frame is None:
                raise ValueError("Invalid JPEG frame")

            t0 = time.perf_counter()
            tracks = self.tracker.detect_and_track(frame)
            inf_ms = (time.perf_counter() - t0) * 1000.0
            h_img, w_img = frame.shape[:2]
            tracks_norm = [
                (p.track_id, ((p.bbox[0] + p.bbox[2]) * 0.5) / max(1, w_img), p.bbox[3] / max(1, h_img))
                for p in tracks
            ]
            with self._lock:
                zones = list(self._zones)
                rules = list(self._rules)
            zm, _ = self.analytics.evaluate(tracks_norm, zones, [])
            _apply_atzri_to_zones(
                frame, tracks, zones, zm, self.motion_analyzer, self.atzri, self.env_provider
            )
            violations = self.analytics.evaluate_rules(zm, zones, rules)
            self.ring.push(frame)
            if violations and self.on_alert is not None:
                for v in violations:
                    self.on_alert(self.camera_id, v, "", "")

            now = time.monotonic()
            with self._lock:
                self._last_frame_mono = now
                self._raw_frame = frame
                self._tracks = tracks
                self._zone_metrics = zm
                self._frame_times = [t for t in self._frame_times if now - t < 5.0] + [now]
                self.metrics.fps = round(len(self._frame_times) / 5.0, 1)
                self.metrics.inference_ms = round(inf_ms, 1)
                self.metrics.tracks_count = len(tracks)
                self.metrics.tracks = tracks
                self.metrics.zones = zm
                self.metrics.status = "online"

    def get_jpeg(self, *, show_boxes: bool = True, blur_faces: bool = False, show_zones: bool = True) -> bytes | None:
        with self._lock:
            if self._raw_frame is None:
                return None
            frame = self._raw_frame.copy()
            tracks = list(self._tracks)
            zones = list(self._zones)
            zm = list(self._zone_metrics)
        rendered = draw_overlays(
            frame,
            tracks,
            show_boxes=show_boxes,
            blur_faces=blur_faces,
            zones=zones,
            zone_metrics=zm,
            show_zones=show_zones,
        )
        ok, buf = cv2.imencode(".jpg", rendered, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
        return buf.tobytes() if ok else None
