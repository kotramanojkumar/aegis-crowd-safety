"""DM-Count ONNX Runtime crowd density estimator for Phase 4 edge inference.

All processing is strictly RAM-only. Zero frame persistence and zero fabricated
weights are permitted.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final, Sequence

import cv2
import numpy as np
import onnxruntime as ort

from edge.camera_adapters.base import FramePacket
from edge.density import DensityEstimate

DM_COUNT_LICENSE_INFO: Final[dict[str, dict[str, str]]] = {
    "dm_count": {
        "upstream": "cvlab-stonybrook/DM-Count",
        "code_license": "MIT",
        "weights_license": (
            "non-commercial research only "
            "(pretrained weights on UCF-QNRF/ShanghaiTech)"
        ),
    },
    "onnxruntime": {
        "upstream": "microsoft/onnxruntime",
        "code_license": "MIT",
    },
}

IMAGENET_MEAN: Final[np.ndarray] = np.array(
    [0.485, 0.456, 0.406], dtype=np.float32
)
IMAGENET_STD: Final[np.ndarray] = np.array(
    [0.229, 0.224, 0.225], dtype=np.float32
)


def _decode_frame_to_bgr(frame: FramePacket) -> np.ndarray:
    """Convert an in-memory FramePacket payload into a (H, W, 3) uint8 BGR array."""
    expected_bytes = frame.width * frame.height * 3
    raw = np.frombuffer(frame.frame_data, dtype=np.uint8)

    if raw.size == expected_bytes:
        return raw.reshape((frame.height, frame.width, 3))

    decoded = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if decoded is not None and decoded.ndim == 3 and decoded.shape[2] == 3:
        return decoded

    if raw.size == 0:
        return np.zeros((frame.height, frame.width, 3), dtype=np.uint8)

    tiled = np.resize(raw, expected_bytes)
    return tiled.reshape((frame.height, frame.width, 3))


def _extract_density_map_2d(raw_output: np.ndarray) -> np.ndarray:
    """Normalize ONNX density output tensor into a 2D float32 array."""
    arr = np.asarray(raw_output, dtype=np.float32)
    squeezed = np.squeeze(arr)
    if squeezed.ndim == 2:
        return squeezed
    if squeezed.ndim == 0:
        return squeezed.reshape((1, 1))
    if squeezed.ndim == 1:
        return squeezed.reshape((1, squeezed.shape[0]))
    # If batch/channel dims remain with size > 1, take first element.
    while squeezed.ndim > 2:
        squeezed = squeezed[0]
    return squeezed


class DMCountONNXEstimator:
    """CPU-first DM-Count ONNX Runtime crowd density map estimator."""

    def __init__(
        self,
        model_path: str | Path,
        *,
        providers: Sequence[str] | None = None,
        input_size: tuple[int, int] | None = None,
    ) -> None:
        resolved = Path(model_path)
        if not resolved.is_file():
            raise FileNotFoundError(
                f"DM-Count ONNX model file does not exist: {resolved}"
            )

        active_providers = (
            list(providers) if providers is not None else ["CPUExecutionProvider"]
        )
        self._model_path = resolved
        self._providers = tuple(active_providers)
        self._input_size = (
            (int(input_size[0]), int(input_size[1]))
            if input_size is not None
            else None
        )
        self._session = ort.InferenceSession(
            str(resolved),
            providers=active_providers,
        )
        inputs = self._session.get_inputs()
        self._input_name = inputs[0].name if inputs else "input"

    @property
    def model_path(self) -> Path:
        return self._model_path

    @property
    def providers(self) -> tuple[str, ...]:
        return self._providers

    @property
    def input_size(self) -> tuple[int, int] | None:
        return self._input_size

    def preprocess(
        self,
        image: np.ndarray,
        *,
        is_rgb: bool = False,
    ) -> np.ndarray:
        """Convert an in-memory HWC uint8 image to ImageNet-normalized NCHW float32."""
        if image.ndim != 3 or image.shape[2] != 3:
            raise ValueError(
                f"Expected HWC 3-channel image, got shape {image.shape!r}"
            )

        img = image
        if self._input_size is not None:
            target_h, target_w = self._input_size
            img = cv2.resize(
                img, (target_w, target_h), interpolation=cv2.INTER_LINEAR
            )

        if not is_rgb:
            img = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        normalized = (img.astype(np.float32) / 255.0 - IMAGENET_MEAN) / IMAGENET_STD
        chw = np.ascontiguousarray(normalized.transpose(2, 0, 1), dtype=np.float32)
        return chw[np.newaxis, ...]

    def predict_density_map(
        self,
        image: np.ndarray,
        *,
        is_rgb: bool = False,
    ) -> np.ndarray:
        """Run ONNX inference on an in-memory HWC image and return 2D density map."""
        tensor = self.preprocess(image, is_rgb=is_rgb)
        outputs = self._session.run(None, {self._input_name: tensor})
        if not outputs:
            raise RuntimeError("DM-Count ONNX session returned no outputs")
        return _extract_density_map_2d(outputs[0])

    def integrate_density_map(
        self,
        density_map: np.ndarray,
        *,
        roi_polygon: Sequence[tuple[float, float]] | None = None,
        image_size: tuple[int, int] | None = None,
    ) -> float:
        """Integrate 2D density map over full frame or optional ROI polygon."""
        dmap = np.asarray(density_map, dtype=np.float32)
        if dmap.ndim != 2:
            raise ValueError(f"Expected 2D density map, got shape {dmap.shape!r}")

        if roi_polygon is None:
            return float(np.sum(dmap))

        if len(roi_polygon) < 3:
            raise ValueError("roi_polygon must contain at least 3 vertices")

        d_h, d_w = dmap.shape
        if image_size is not None:
            img_w, img_h = int(image_size[0]), int(image_size[1])
            if img_w <= 0 or img_h <= 0:
                raise ValueError("image_size dimensions must be positive")
            scale_x = d_w / float(img_w)
            scale_y = d_h / float(img_h)
        else:
            scale_x = 1.0
            scale_y = 1.0

        scaled_pts = np.array(
            [[x * scale_x, y * scale_y] for x, y in roi_polygon],
            dtype=np.float32,
        )
        poly_int = np.round(scaled_pts).astype(np.int32).reshape((-1, 1, 2))
        mask = np.zeros((d_h, d_w), dtype=np.float32)
        cv2.fillPoly(mask, [poly_int], 1.0)
        return float(np.sum(dmap * mask))

    def estimate_frame(
        self,
        frame: FramePacket,
        *,
        area_m2: float | None = None,
        roi_polygon: Sequence[tuple[float, float]] | None = None,
    ) -> DensityEstimate:
        """Estimate crowd count and optional physical density from a RAM FramePacket."""
        if area_m2 is not None and area_m2 <= 0.0:
            raise ValueError("area_m2 must be > 0")

        bgr = _decode_frame_to_bgr(frame)
        density_map = self.predict_density_map(bgr, is_rgb=False)
        raw_count = self.integrate_density_map(
            density_map,
            roi_polygon=roi_polygon,
            image_size=(frame.width, frame.height),
        )
        non_neg_count = max(0.0, raw_count)
        density_per_sqm = (
            non_neg_count / float(area_m2) if area_m2 is not None else 0.0
        )

        return DensityEstimate(
            camera_id=frame.camera_id,
            timestamp_ns=frame.timestamp_ns,
            is_simulated=frame.is_simulated,
            head_count=int(round(non_neg_count)),
            density_per_sqm=float(density_per_sqm),
        )


__all__ = [
    "DMCountONNXEstimator",
    "DM_COUNT_LICENSE_INFO",
    "IMAGENET_MEAN",
    "IMAGENET_STD",
]
