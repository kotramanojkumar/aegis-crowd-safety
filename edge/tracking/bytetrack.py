"""ByteTrack-inspired two-stage multi-object tracker and tripwire counter.

Implements temporary integer track IDs with constant-velocity smoothing and
zero biometric or re-identification embeddings.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import numpy as np
from scipy.optimize import linear_sum_assignment

from edge.detection import Detection, DetectionBatch
from edge.tracking import Track, TrackingBatch

BYTE_TRACK_LICENSE: Final[str] = "MIT"
BYTE_TRACK_UPSTREAM: Final[str] = "ifzhang/ByteTrack"


def extract_foot_point(detection: Detection) -> tuple[float, float]:
    """Extract bottom-center foot-point ((x1 + x2) / 2.0, y2) in image pixels."""
    return ((detection.x1 + detection.x2) / 2.0, float(detection.y2))


def _xyxy_to_cxcywh(det: Detection) -> np.ndarray:
    w = max(1.0, det.x2 - det.x1)
    h = max(1.0, det.y2 - det.y1)
    cx = det.x1 + 0.5 * w
    cy = det.y1 + 0.5 * h
    return np.array([cx, cy, w, h], dtype=np.float64)


def _cxcywh_to_xyxy(state: np.ndarray) -> tuple[float, float, float, float]:
    cx, cy, w, h = float(state[0]), float(state[1]), float(state[2]), float(state[3])
    half_w = 0.5 * max(1.0, w)
    half_h = 0.5 * max(1.0, h)
    return (cx - half_w, cy - half_h, cx + half_w, cy + half_h)


def _iou_matrix(boxes_a: np.ndarray, boxes_b: np.ndarray) -> np.ndarray:
    """Compute pairwise IoU matrix of shape (len(boxes_a), len(boxes_b))."""
    if boxes_a.shape[0] == 0 or boxes_b.shape[0] == 0:
        return np.zeros((boxes_a.shape[0], boxes_b.shape[0]), dtype=np.float64)

    ax1 = boxes_a[:, 0:1]
    ay1 = boxes_a[:, 1:2]
    ax2 = boxes_a[:, 2:3]
    ay2 = boxes_a[:, 3:4]

    bx1 = boxes_b[:, 0:1].T
    by1 = boxes_b[:, 1:2].T
    bx2 = boxes_b[:, 2:3].T
    by2 = boxes_b[:, 3:4].T

    inter_w = np.maximum(0.0, np.minimum(ax2, bx2) - np.maximum(ax1, bx1))
    inter_h = np.maximum(0.0, np.minimum(ay2, by2) - np.maximum(ay1, by1))
    inter = inter_w * inter_h

    area_a = np.maximum(0.0, ax2 - ax1) * np.maximum(0.0, ay2 - ay1)
    area_b = np.maximum(0.0, bx2 - bx1) * np.maximum(0.0, by2 - by1)
    union = area_a + area_b - inter
    return np.where(union > 0.0, inter / union, 0.0)


def _match_iou(
    track_boxes: np.ndarray,
    det_boxes: np.ndarray,
    min_iou: float,
) -> tuple[list[tuple[int, int]], list[int], list[int]]:
    """Solve linear assignment on (1 - IoU) cost and filter by min_iou."""
    n_tracks = track_boxes.shape[0]
    n_dets = det_boxes.shape[0]
    if n_tracks == 0 or n_dets == 0:
        return [], list(range(n_tracks)), list(range(n_dets))

    ious = _iou_matrix(track_boxes, det_boxes)
    cost = 1.0 - ious
    row_ind, col_ind = linear_sum_assignment(cost)

    matched: list[tuple[int, int]] = []
    unmatched_tracks = set(range(n_tracks))
    unmatched_dets = set(range(n_dets))

    for r, c in zip(row_ind, col_ind, strict=True):
        if ious[r, c] >= min_iou:
            matched.append((int(r), int(c)))
            unmatched_tracks.discard(int(r))
            unmatched_dets.discard(int(c))

    return matched, sorted(unmatched_tracks), sorted(unmatched_dets)


@dataclass
class _TrackState:
    """Internal constant-velocity smoothed track state."""

    track_id: int
    cx: float
    cy: float
    w: float
    h: float
    vx: float = 0.0
    vy: float = 0.0
    confidence: float = 1.0
    label: str = "person"
    time_since_update: int = 0
    hits: int = 1

    def predict(self, velocity_decay: float = 0.9) -> None:
        self.cx += self.vx
        self.cy += self.vy
        self.vx *= velocity_decay
        self.vy *= velocity_decay

    def update(self, det: Detection, alpha: float = 0.65) -> None:
        meas = _xyxy_to_cxcywh(det)
        dx = float(meas[0]) - self.cx
        dy = float(meas[1]) - self.cy
        # Smooth constant-velocity estimate (dt = 1 frame).
        self.vx = alpha * dx + (1.0 - alpha) * self.vx
        self.vy = alpha * dy + (1.0 - alpha) * self.vy
        self.cx = float(meas[0])
        self.cy = float(meas[1])
        self.w = alpha * float(meas[2]) + (1.0 - alpha) * self.w
        self.h = alpha * float(meas[3]) + (1.0 - alpha) * self.h
        self.confidence = float(det.confidence)
        self.label = det.label
        self.time_since_update = 0
        self.hits += 1

    def predicted_xyxy(self) -> tuple[float, float, float, float]:
        return _cxcywh_to_xyxy(np.array([self.cx, self.cy, self.w, self.h]))

    def to_track(self) -> Track:
        x1, y1, x2, y2 = self.predicted_xyxy()
        return Track(
            track_id=self.track_id,
            detection=Detection(
                x1=x1,
                y1=y1,
                x2=x2,
                y2=y2,
                confidence=self.confidence,
                label=self.label,
            ),
            vx=float(self.vx),
            vy=float(self.vy),
        )


class ByteTracker:
    """Two-stage ByteTrack multi-object tracker with temporary integer IDs."""

    def __init__(
        self,
        *,
        track_thresh: float = 0.5,
        low_thresh: float = 0.1,
        match_thresh: float = 0.8,
        low_match_thresh: float = 0.85,
        max_time_lost: int = 30,
    ) -> None:
        if not (0.0 <= low_thresh <= track_thresh <= 1.0):
            raise ValueError(
                "Thresholds must satisfy 0.0 <= low_thresh <= track_thresh <= 1.0"
            )
        if max_time_lost < 1:
            raise ValueError("max_time_lost must be >= 1")

        self._track_thresh = float(track_thresh)
        self._low_thresh = float(low_thresh)
        self._min_iou_high = max(0.0, 1.0 - float(match_thresh))
        self._min_iou_low = max(0.0, 1.0 - float(low_match_thresh))
        self._max_time_lost = int(max_time_lost)
        self._next_track_id = 1
        self._tracks: list[_TrackState] = []

    @staticmethod
    def extract_foot_point(detection: Detection) -> tuple[float, float]:
        """Return ((x1 + x2) / 2.0, y2) foot-point for a Detection."""
        return extract_foot_point(detection)

    @property
    def active_track_count(self) -> int:
        """Number of currently tracked (non-lost) entities."""
        return sum(1 for t in self._tracks if t.time_since_update == 0)

    def _allocate_track(self, det: Detection) -> _TrackState:
        meas = _xyxy_to_cxcywh(det)
        track = _TrackState(
            track_id=self._next_track_id,
            cx=float(meas[0]),
            cy=float(meas[1]),
            w=float(meas[2]),
            h=float(meas[3]),
            confidence=float(det.confidence),
            label=det.label,
        )
        self._next_track_id += 1
        return track

    def update(self, batch: DetectionBatch) -> TrackingBatch:
        """Run two-stage ByteTrack association on a DetectionBatch."""
        high_dets: list[Detection] = []
        low_dets: list[Detection] = []
        for det in batch.detections:
            if det.confidence >= self._track_thresh:
                high_dets.append(det)
            elif det.confidence >= self._low_thresh:
                low_dets.append(det)

        for track in self._tracks:
            track.predict()

        track_boxes = (
            np.array([t.predicted_xyxy() for t in self._tracks], dtype=np.float64)
            if self._tracks
            else np.empty((0, 4), dtype=np.float64)
        )
        high_boxes = (
            np.array(
                [[d.x1, d.y1, d.x2, d.y2] for d in high_dets], dtype=np.float64
            )
            if high_dets
            else np.empty((0, 4), dtype=np.float64)
        )

        # Stage 1: match all tracks against high-confidence detections.
        matched_high, unmatched_track_idx, unmatched_high_idx = _match_iou(
            track_boxes,
            high_boxes,
            min_iou=self._min_iou_high,
        )
        for t_idx, d_idx in matched_high:
            self._tracks[t_idx].update(high_dets[d_idx])

        # Stage 2: match remaining tracks against low-confidence detections.
        still_unmatched_track_idx = list(unmatched_track_idx)
        if unmatched_track_idx and low_dets:
            rem_boxes = track_boxes[unmatched_track_idx]
            low_boxes = np.array(
                [[d.x1, d.y1, d.x2, d.y2] for d in low_dets], dtype=np.float64
            )
            matched_low, rem_unmatched_local, _ = _match_iou(
                rem_boxes,
                low_boxes,
                min_iou=self._min_iou_low,
            )
            for local_t_idx, d_idx in matched_low:
                t_idx = unmatched_track_idx[local_t_idx]
                self._tracks[t_idx].update(low_dets[d_idx])
            still_unmatched_track_idx = [
                unmatched_track_idx[i] for i in rem_unmatched_local
            ]

        for t_idx in still_unmatched_track_idx:
            self._tracks[t_idx].time_since_update += 1

        # Purge lost tracks exceeding max_time_lost.
        self._tracks = [
            t for t in self._tracks if t.time_since_update <= self._max_time_lost
        ]

        # Initialize new temporary tracks from unmatched high-confidence detections.
        for d_idx in unmatched_high_idx:
            self._tracks.append(self._allocate_track(high_dets[d_idx]))

        active = tuple(
            t.to_track() for t in self._tracks if t.time_since_update == 0
        )
        return TrackingBatch(
            camera_id=batch.camera_id,
            timestamp_ns=batch.timestamp_ns,
            is_simulated=batch.is_simulated,
            tracks=active,
        )


def _cross_2d(
    origin: tuple[float, float],
    a: tuple[float, float],
    b: tuple[float, float],
) -> float:
    """2D cross product (a - origin) x (b - origin)."""
    return (a[0] - origin[0]) * (b[1] - origin[1]) - (a[1] - origin[1]) * (
        b[0] - origin[0]
    )


def _segments_intersect(
    a1: tuple[float, float],
    a2: tuple[float, float],
    b1: tuple[float, float],
    b2: tuple[float, float],
) -> bool:
    """Return True if closed 2D segments a1-a2 and b1-b2 intersect."""
    if (
        max(a1[0], a2[0]) < min(b1[0], b2[0])
        or max(b1[0], b2[0]) < min(a1[0], a2[0])
        or max(a1[1], a2[1]) < min(b1[1], b2[1])
        or max(b1[1], b2[1]) < min(a1[1], a2[1])
    ):
        return False

    d1 = _cross_2d(b1, b2, a1)
    d2 = _cross_2d(b1, b2, a2)
    d3 = _cross_2d(a1, a2, b1)
    d4 = _cross_2d(a1, a2, b2)
    return (d1 * d2 <= 0.0) and (d3 * d4 <= 0.0)


class TripwireCounter:
    """Signed virtual tripwire counter with per-track duplicate prevention."""

    def __init__(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
    ) -> None:
        if p1 == p2:
            raise ValueError("Tripwire endpoints p1 and p2 must be distinct")
        self._p1 = (float(p1[0]), float(p1[1]))
        self._p2 = (float(p2[0]), float(p2[1]))
        self._prev_points: dict[int, tuple[float, float]] = {}
        self._counted_track_ids: set[int] = set()
        self._in_count = 0
        self._out_count = 0

    @property
    def in_count(self) -> int:
        return self._in_count

    @property
    def out_count(self) -> int:
        return self._out_count

    @property
    def net_count(self) -> int:
        return self._in_count - self._out_count

    def update(self, batch: TrackingBatch) -> tuple[int, int]:
        """Update signed crossing counts from a TrackingBatch."""
        for track in batch.tracks:
            curr = extract_foot_point(track.detection)
            prev = self._prev_points.get(track.track_id)
            if (
                prev is not None
                and track.track_id not in self._counted_track_ids
                and _segments_intersect(prev, curr, self._p1, self._p2)
            ):
                d_prev = _cross_2d(self._p1, self._p2, prev)
                d_curr = _cross_2d(self._p1, self._p2, curr)
                if d_prev < 0.0 <= d_curr:
                    self._in_count += 1
                    self._counted_track_ids.add(track.track_id)
                elif d_prev > 0.0 >= d_curr:
                    self._out_count += 1
                    self._counted_track_ids.add(track.track_id)

            self._prev_points[track.track_id] = curr

        return self._in_count, self._out_count


__all__ = [
    "BYTE_TRACK_LICENSE",
    "BYTE_TRACK_UPSTREAM",
    "ByteTracker",
    "TripwireCounter",
    "extract_foot_point",
]
