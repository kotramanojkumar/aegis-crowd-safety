"""YOLOX-Nano ONNX Runtime person detector for Phase 2 edge inference.

All processing is strictly RAM-only. Zero face recognition, zero biometric
identification, and zero frame persistence are permitted.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final, Sequence

import cv2
import numpy as np
import onnxruntime as ort

from edge.camera_adapters.base import FramePacket
from edge.detection import Detection, DetectionBatch

YOLOX_LICENSE_INFO: Final[dict[str, dict[str, str]]] = {
    "yolox": {
        "upstream": "Megvii-BaseDetection/YOLOX",
        "license": "Apache-2.0",
    },
    "onnxruntime": {
        "upstream": "microsoft/onnxruntime",
        "license": "MIT",
    },
}

DEFAULT_INPUT_SIZE: Final[tuple[int, int]] = (416, 416)
DEFAULT_STRIDES: Final[tuple[int, ...]] = (8, 16, 32)
PERSON_CLASS_ID: Final[int] = 0
LETTERBOX_PAD_VALUE: Final[int] = 114


def _nms_boxes(
    boxes: np.ndarray,
    scores: np.ndarray,
    iou_threshold: float,
) -> list[int]:
    """Run greedy IoU Non-Maximum Suppression on xyxy boxes."""
    if boxes.shape[0] == 0:
        return []

    x1 = boxes[:, 0]
    y1 = boxes[:, 1]
    x2 = boxes[:, 2]
    y2 = boxes[:, 3]
    areas = np.maximum(0.0, x2 - x1) * np.maximum(0.0, y2 - y1)
    order = scores.argsort()[::-1]

    keep: list[int] = []
    while order.size > 0:
        i = int(order[0])
        keep.append(i)
        if order.size == 1:
            break

        xx1 = np.maximum(x1[i], x1[order[1:]])
        yy1 = np.maximum(y1[i], y1[order[1:]])
        xx2 = np.minimum(x2[i], x2[order[1:]])
        yy2 = np.minimum(y2[i], y2[order[1:]])

        inter_w = np.maximum(0.0, xx2 - xx1)
        inter_h = np.maximum(0.0, yy2 - yy1)
        inter = inter_w * inter_h

        union = areas[i] + areas[order[1:]] - inter
        iou = np.where(union > 0.0, inter / union, 0.0)
        remaining = np.where(iou <= iou_threshold)[0]
        order = order[remaining + 1]

    return keep


def _decode_frame_to_bgr(frame: FramePacket) -> np.ndarray:
    """Convert an in-memory FramePacket payload into a (H, W, 3) uint8 array."""
    expected_bytes = frame.width * frame.height * 3
    raw = np.frombuffer(frame.frame_data, dtype=np.uint8)

    if raw.size == expected_bytes:
        return raw.reshape((frame.height, frame.width, 3))

    decoded = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if decoded is not None and decoded.ndim == 3 and decoded.shape[2] == 3:
        return decoded

    # Synthetic/compact payloads (e.g. SimulatedCameraAdapter) are expanded in RAM.
    if raw.size == 0:
        return np.zeros((frame.height, frame.width, 3), dtype=np.uint8)
    tiled = np.resize(raw, expected_bytes)
    return tiled.reshape((frame.height, frame.width, 3))


class YOLOXNanoDetector:
    """CPU-first YOLOX-Nano ONNX Runtime person detector."""

    def __init__(
        self,
        model_path: str | Path,
        *,
        providers: Sequence[str] | None = None,
        input_size: tuple[int, int] = DEFAULT_INPUT_SIZE,
        strides: Sequence[int] = DEFAULT_STRIDES,
        conf_threshold: float = 0.25,
        nms_threshold: float = 0.45,
        swap_rb: bool = False,
        person_class_id: int = PERSON_CLASS_ID,
    ) -> None:
        resolved = Path(model_path)
        if not resolved.is_file():
            raise FileNotFoundError(
                f"YOLOX ONNX model file does not exist: {resolved}"
            )

        active_providers = (
            list(providers) if providers is not None else ["CPUExecutionProvider"]
        )
        self._model_path = resolved
        self._providers = tuple(active_providers)
        self._input_size = (int(input_size[0]), int(input_size[1]))
        self._strides = tuple(int(s) for s in strides)
        self._conf_threshold = float(conf_threshold)
        self._nms_threshold = float(nms_threshold)
        self._swap_rb = bool(swap_rb)
        self._person_class_id = int(person_class_id)

        self._session = ort.InferenceSession(
            str(resolved),
            providers=active_providers,
        )
        inputs = self._session.get_inputs()
        self._input_name = inputs[0].name if inputs else "images"

    @property
    def input_size(self) -> tuple[int, int]:
        """Return (height, width) expected by the ONNX model."""
        return self._input_size

    @property
    def providers(self) -> tuple[str, ...]:
        """Return configured ONNX Runtime execution providers."""
        return self._providers

    def preprocess(self, image: np.ndarray) -> tuple[np.ndarray, float]:
        """Letterbox-resize an in-memory HWC image to NCHW float32 tensor + scale."""
        if image.ndim != 3 or image.shape[2] != 3:
            raise ValueError(
                f"Expected HWC 3-channel image, got shape {image.shape!r}"
            )

        orig_h, orig_w = image.shape[:2]
        target_h, target_w = self._input_size
        scale = min(target_h / orig_h, target_w / orig_w)
        resized_w = max(1, int(orig_w * scale))
        resized_h = max(1, int(orig_h * scale))

        resized = cv2.resize(
            image,
            (resized_w, resized_h),
            interpolation=cv2.INTER_LINEAR,
        )
        padded = np.full(
            (target_h, target_w, 3),
            LETTERBOX_PAD_VALUE,
            dtype=np.uint8,
        )
        padded[:resized_h, :resized_w] = resized

        if self._swap_rb:
            padded = padded[:, :, ::-1]

        chw = np.ascontiguousarray(padded.transpose(2, 0, 1), dtype=np.float32)
        return chw[np.newaxis, ...], float(scale)

    def decode_outputs(
        self,
        raw_output: np.ndarray,
        scale: float,
        orig_size: tuple[int, int] | None = None,
    ) -> tuple[Detection, ...]:
        """Decode YOLOX grid/stride predictions, filter person class, and apply NMS."""
        preds = np.asarray(raw_output, dtype=np.float32)
        if preds.ndim == 3:
            preds = preds[0]
        if preds.ndim != 2 or preds.shape[1] < 6:
            raise ValueError(
                f"Unexpected YOLOX output shape {raw_output.shape!r}; "
                "expected (1, N, 5+C) or (N, 5+C)"
            )

        grids: list[np.ndarray] = []
        expanded_strides: list[np.ndarray] = []
        target_h, target_w = self._input_size
        for stride in self._strides:
            grid_h = target_h // stride
            grid_w = target_w // stride
            xv, yv = np.meshgrid(np.arange(grid_w), np.arange(grid_h))
            grid = np.stack((xv, yv), axis=2).reshape(-1, 2).astype(np.float32)
            grids.append(grid)
            expanded_strides.append(
                np.full((grid.shape[0], 1), stride, dtype=np.float32)
            )

        all_grids = np.concatenate(grids, axis=0)
        all_strides = np.concatenate(expanded_strides, axis=0)
        if preds.shape[0] != all_grids.shape[0]:
            raise ValueError(
                f"Anchor count mismatch: model emitted {preds.shape[0]} rows, "
                f"expected {all_grids.shape[0]} for input_size={self._input_size} "
                f"and strides={self._strides}"
            )

        cx = (preds[:, 0] + all_grids[:, 0]) * all_strides[:, 0]
        cy = (preds[:, 1] + all_grids[:, 1]) * all_strides[:, 0]
        bw = np.exp(np.clip(preds[:, 2], -20.0, 20.0)) * all_strides[:, 0]
        bh = np.exp(np.clip(preds[:, 3], -20.0, 20.0)) * all_strides[:, 0]

        inv_scale = 1.0 / max(scale, 1e-6)
        x1 = (cx - 0.5 * bw) * inv_scale
        y1 = (cy - 0.5 * bh) * inv_scale
        x2 = (cx + 0.5 * bw) * inv_scale
        y2 = (cy + 0.5 * bh) * inv_scale

        if orig_size is not None:
            orig_h, orig_w = orig_size
            x1 = np.clip(x1, 0.0, float(orig_w))
            y1 = np.clip(y1, 0.0, float(orig_h))
            x2 = np.clip(x2, 0.0, float(orig_w))
            y2 = np.clip(y2, 0.0, float(orig_h))

        obj_conf = preds[:, 4]
        cls_scores = preds[:, 5:]
        best_cls = np.argmax(cls_scores, axis=1)
        person_mask = best_cls == self._person_class_id
        scores = obj_conf * cls_scores[:, self._person_class_id]

        keep_mask = person_mask & (scores >= self._conf_threshold)
        if not np.any(keep_mask):
            return ()

        boxes = np.stack((x1, y1, x2, y2), axis=1)[keep_mask]
        kept_scores = scores[keep_mask]
        indices = _nms_boxes(boxes, kept_scores, self._nms_threshold)

        return tuple(
            Detection(
                x1=float(boxes[idx, 0]),
                y1=float(boxes[idx, 1]),
                x2=float(boxes[idx, 2]),
                y2=float(boxes[idx, 3]),
                confidence=float(kept_scores[idx]),
                label="person",
            )
            for idx in indices
        )

    def detect(self, frame: FramePacket) -> DetectionBatch:
        """Run YOLOX-Nano inference on a RAM-only FramePacket."""
        image = _decode_frame_to_bgr(frame)
        tensor, scale = self.preprocess(image)
        outputs = self._session.run(None, {self._input_name: tensor})
        detections = self.decode_outputs(
            outputs[0],
            scale=scale,
            orig_size=(image.shape[0], image.shape[1]),
        )
        return DetectionBatch(
            camera_id=frame.camera_id,
            timestamp_ns=frame.timestamp_ns,
            is_simulated=frame.is_simulated,
            detections=detections,
        )


__all__ = ["YOLOX_LICENSE_INFO", "YOLOXNanoDetector"]
