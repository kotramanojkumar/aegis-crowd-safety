"""Camera homography calibration routes for ground-plane density estimation."""

from __future__ import annotations

import cv2
import numpy as np
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.auth import get_current_user, require_roles
from backend.contracts import Role, UserClaims
from backend.database import EntityNotFoundError, InMemoryAegisRepository, get_repository

router = APIRouter(prefix="/api/v1/cameras", tags=["calibration"])


class CalibrationPointPair(BaseModel):
    """Image pixel to ground-plane metric coordinate correspondence."""

    model_config = ConfigDict(extra="forbid")

    image_x: float
    image_y: float
    ground_x_m: float
    ground_y_m: float


class CameraCalibrationRequest(BaseModel):
    """Calibration request containing at least 4 non-collinear point pairs."""

    model_config = ConfigDict(extra="forbid")

    points: list[CalibrationPointPair] = Field(min_length=4)


class CameraCalibrationResponse(BaseModel):
    """Camera homography calibration state and 3x3 matrix."""

    camera_id: str
    is_calibrated: bool
    homography_matrix: list[list[float]] | None = None


def _compute_homography_matrix(points: list[CalibrationPointPair]) -> list[list[float]]:
    """Compute a non-singular 3x3 homography matrix from image to ground plane."""
    src_pts = np.array([[p.image_x, p.image_y] for p in points], dtype=np.float64)
    dst_pts = np.array([[p.ground_x_m, p.ground_y_m] for p in points], dtype=np.float64)

    matrix, _ = cv2.findHomography(src_pts, dst_pts, method=0)
    if matrix is None or matrix.shape != (3, 3) or not np.all(np.isfinite(matrix)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Calibration points are degenerate; homography could not be computed.",
        )

    if np.linalg.matrix_rank(matrix) < 3 or abs(float(np.linalg.det(matrix))) < 1e-9:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Calibration points are collinear or degenerate.",
        )

    return [[float(val) for val in row] for row in matrix.tolist()]


@router.post("/{camera_id}/calibrate", response_model=CameraCalibrationResponse)
def calibrate_camera(
    camera_id: str,
    payload: CameraCalibrationRequest,
    current_user: UserClaims = Depends(require_roles(Role.admin, Role.supervisor)),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> CameraCalibrationResponse:
    """Compute and persist a 3x3 ground-plane homography matrix for a camera."""
    camera = repo.get_camera(camera_id)
    if camera is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )

    homography_matrix = _compute_homography_matrix(payload.points)

    try:
        updated = repo.set_camera_calibration(
            camera_id,
            homography_matrix=homography_matrix,
        )
    except EntityNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc

    repo.append_audit_log(
        actor_id=current_user.sub,
        actor_role=current_user.role.value,
        action="camera.calibrated",
        resource_type="camera",
        resource_id=updated.id,
        details={
            "code": updated.code,
            "num_points": len(payload.points),
            "is_calibrated": updated.is_calibrated,
        },
    )

    return CameraCalibrationResponse(
        camera_id=updated.id,
        is_calibrated=updated.is_calibrated,
        homography_matrix=updated.homography_matrix,
    )


@router.get("/{camera_id}/calibration", response_model=CameraCalibrationResponse)
def get_camera_calibration(
    camera_id: str,
    current_user: UserClaims = Depends(get_current_user),
    repo: InMemoryAegisRepository = Depends(get_repository),
) -> CameraCalibrationResponse:
    """Return calibration status and stored 3x3 homography matrix for a camera."""
    _ = current_user
    camera = repo.get_camera(camera_id)
    if camera is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Camera '{camera_id}' not found.",
        )

    return CameraCalibrationResponse(
        camera_id=camera.id,
        is_calibrated=camera.is_calibrated,
        homography_matrix=camera.homography_matrix,
    )
