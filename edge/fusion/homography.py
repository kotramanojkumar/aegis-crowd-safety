"""Planar ground-plane homography calibration and Fruin Level of Service."""

from __future__ import annotations

import math
from typing import Literal, Sequence

import cv2
import numpy as np

FruinLOS = Literal["A", "B", "C", "D", "E", "F"]


def _has_non_collinear_triple(points: np.ndarray, tol: float = 1e-6) -> bool:
    """Return True if at least one triple of 2D points has non-zero area."""
    n = points.shape[0]
    for i in range(n - 2):
        x1, y1 = points[i]
        for j in range(i + 1, n - 1):
            x2, y2 = points[j]
            for k in range(j + 1, n):
                x3, y3 = points[k]
                twice_area = abs(
                    (x2 - x1) * (y3 - y1) - (y2 - y1) * (x3 - x1)
                )
                if twice_area > tol:
                    return True
    return False


def shoelace_area(vertices: Sequence[tuple[float, float]]) -> float:
    """Compute polygon area using the 2D shoelace formula."""
    if len(vertices) < 3:
        raise ValueError("At least 3 vertices are required to compute polygon area")
    pts = np.asarray(vertices, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[1] != 2:
        raise ValueError("vertices must be a sequence of (x, y) pairs")
    x = pts[:, 0]
    y = pts[:, 1]
    area = 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))
    return area


def fruin_level_of_service(density_p_m2: float) -> FruinLOS:
    """Classify pedestrian density (persons/m^2) into Fruin (1971) LOS A..F."""
    d = float(density_p_m2)
    if math.isnan(d) or d < 0.0:
        raise ValueError("density_p_m2 must be a non-negative finite number")
    if d < 0.31:
        return "A"
    if d < 0.43:
        return "B"
    if d < 0.72:
        return "C"
    if d < 1.08:
        return "D"
    if d < 2.17:
        return "E"
    return "F"


class HomographyCalibrator:
    """Image-to-ground-plane 3x3 homography calibrator and metric density helper."""

    def __init__(
        self,
        image_points: Sequence[tuple[float, float]] | None = None,
        ground_points: Sequence[tuple[float, float]] | None = None,
    ) -> None:
        self._homography: np.ndarray | None = None
        if image_points is not None or ground_points is not None:
            if image_points is None or ground_points is None:
                raise ValueError(
                    "Both image_points and ground_points must be provided together"
                )
            self.calibrate(image_points, ground_points)

    @property
    def is_calibrated(self) -> bool:
        return self._homography is not None

    @property
    def homography_matrix(self) -> np.ndarray:
        if self._homography is None:
            raise RuntimeError(
                "HomographyCalibrator is not calibrated; cannot access matrix"
            )
        return self._homography.copy()

    def calibrate(
        self,
        image_points: Sequence[tuple[float, float]],
        ground_points: Sequence[tuple[float, float]],
    ) -> np.ndarray:
        """Fit 3x3 homography from >= 4 non-collinear (image_xy, ground_xy) pairs."""
        if len(image_points) != len(ground_points):
            raise ValueError(
                "image_points and ground_points must have the same length"
            )
        if len(image_points) < 4:
            raise ValueError(
                f"At least 4 point pairs are required, got {len(image_points)}"
            )

        src = np.asarray(image_points, dtype=np.float64)
        dst = np.asarray(ground_points, dtype=np.float64)
        if src.ndim != 2 or src.shape[1] != 2 or dst.ndim != 2 or dst.shape[1] != 2:
            raise ValueError("Points must be sequences of (x, y) pairs")

        if not _has_non_collinear_triple(src):
            raise ValueError("image_points are collinear; cannot compute homography")
        if not _has_non_collinear_triple(dst):
            raise ValueError("ground_points are collinear; cannot compute homography")

        matrix, _status = cv2.findHomography(src, dst, method=0)
        if matrix is None or matrix.shape != (3, 3):
            raise ValueError("cv2.findHomography failed to compute a valid 3x3 matrix")
        if abs(float(np.linalg.det(matrix))) < 1e-12:
            raise ValueError("Computed homography matrix is singular")

        self._homography = matrix.astype(np.float64)
        return self._homography.copy()

    def project_point(self, u: float, v: float) -> tuple[float, float]:
        """Project a single image foot-point (u, v) to ground plane (x_m, y_m)."""
        if self._homography is None:
            raise RuntimeError(
                "HomographyCalibrator is not calibrated; cannot project point"
            )
        vec = self._homography @ np.array([float(u), float(v), 1.0], dtype=np.float64)
        w = float(vec[2])
        if abs(w) < 1e-9:
            raise ValueError("Homography projection hit point at infinity (w ~ 0)")
        return (float(vec[0] / w), float(vec[1] / w))

    def project_points(
        self, points: Sequence[tuple[float, float]]
    ) -> list[tuple[float, float]]:
        """Project a sequence of image points (u, v) to ground plane (x_m, y_m)."""
        if self._homography is None:
            raise RuntimeError(
                "HomographyCalibrator is not calibrated; cannot project points"
            )
        return [self.project_point(u, v) for u, v in points]

    def polygon_area_m2(
        self, image_polygon: Sequence[tuple[float, float]]
    ) -> float:
        """Project image polygon to ground plane and compute area in m^2."""
        if self._homography is None:
            raise RuntimeError(
                "HomographyCalibrator is not calibrated; cannot compute area_m2"
            )
        if len(image_polygon) < 3:
            raise ValueError("image_polygon must have at least 3 vertices")
        ground_poly = self.project_points(image_polygon)
        return shoelace_area(ground_poly)

    def estimate_density_p_m2(self, count: float, area_m2: float) -> float:
        """Compute physical crowd density (persons/m^2) when calibrated."""
        if self._homography is None:
            raise RuntimeError(
                "HomographyCalibrator is not calibrated; "
                "cannot treat uncalibrated count as physical density"
            )
        if count < 0.0:
            raise ValueError("count must be >= 0")
        if area_m2 <= 0.0:
            raise ValueError("area_m2 must be > 0")
        return float(count) / float(area_m2)


__all__ = [
    "FruinLOS",
    "HomographyCalibrator",
    "fruin_level_of_service",
    "shoelace_area",
]
