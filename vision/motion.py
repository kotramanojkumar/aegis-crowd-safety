"""Independent per-zone optical-flow motion & flow-inconsistency analyzer."""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from .analytics import ZoneConfig


@dataclass
class ZoneMotionResult:
    zone_id: str
    motion_magnitude: float
    flow_inconsistency: float  # [0, 1], 0 = uniform direction, 1 = opposing/chaotic flow
    motion_anomaly: float      # [0, 1], normalized spike above baseline
    dominant_angle_deg: float


class PerZoneMotionAnalyzer:
    """Computes Farneback optical flow once per frame and isolates metrics per polygon zone."""

    def __init__(self, flow_width: int = 240) -> None:
        self.flow_width = flow_width
        self._prev_gray: np.ndarray | None = None
        self._ema_mag: dict[str, float] = {}

    def analyze(self, frame: np.ndarray, zones: list[ZoneConfig]) -> dict[str, ZoneMotionResult]:
        if not zones or frame is None or frame.size == 0:
            return {}

        h0, w0 = frame.shape[:2]
        scale = self.flow_width / max(1, w0)
        fh, fw = max(32, int(h0 * scale)), max(32, self.flow_width)
        small = cv2.resize(frame, (fw, fh))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)

        if self._prev_gray is None or self._prev_gray.shape != gray.shape:
            self._prev_gray = gray
            return {
                z.id: ZoneMotionResult(z.id, 0.0, 0.0, 0.0, 0.0)
                for z in zones
                if z.active
            }

        flow = cv2.calcOpticalFlowFarneback(
            self._prev_gray, gray, None, 0.5, 2, 11, 2, 5, 1.1, 0
        )
        self._prev_gray = gray

        fx = flow[..., 0]
        fy = flow[..., 1]
        mag = np.hypot(fx, fy)

        results: dict[str, ZoneMotionResult] = {}
        for z in zones:
            if not z.active or len(z.polygon_norm) < 3:
                continue
            mask = np.zeros((fh, fw), dtype=np.uint8)
            pts = np.array([[int(px * fw), int(py * fh)] for px, py in z.polygon_norm], dtype=np.int32)
            cv2.fillPoly(mask, [pts], 1)

            zone_mags = mag[mask == 1]
            if zone_mags.size == 0:
                results[z.id] = ZoneMotionResult(z.id, 0.0, 0.0, 0.0, 0.0)
                continue

            mean_mag = float(np.mean(zone_mags))
            # Active motion pixels (> 0.35 px/frame) for directional consistency
            active_idx = (mask == 1) & (mag > 0.35)
            if np.any(active_idx):
                afx = fx[active_idx]
                afy = fy[active_idx]
                amag = mag[active_idx]
                ux = float(np.mean(afx / amag))
                uy = float(np.mean(afy / amag))
                r_bar = min(1.0, math.hypot(ux, uy))
                inconsistency = round(1.0 - r_bar, 3)
                angle_deg = round(math.degrees(math.atan2(uy, ux)), 1)
            else:
                inconsistency = 0.0
                angle_deg = 0.0

            prev_ema = self._ema_mag.get(z.id, mean_mag)
            self._ema_mag[z.id] = 0.9 * prev_ema + 0.1 * mean_mag
            spike = max(0.0, mean_mag - prev_ema * 1.35)
            anomaly = round(min(1.0, (mean_mag / 6.0) * 0.6 + (spike / 3.0) * 0.4), 3)

            results[z.id] = ZoneMotionResult(
                zone_id=z.id,
                motion_magnitude=round(mean_mag, 3),
                flow_inconsistency=inconsistency,
                motion_anomaly=anomaly,
                dominant_angle_deg=angle_deg,
            )

        return results
