"""Phase 4 unit tests for DM-Count ONNX, Homography, Hybrid Kalman, and Regime Switching."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from edge.camera_adapters.base import AdapterHealth, FramePacket
from edge.density.dm_count_onnx import (
    DM_COUNT_LICENSE_INFO,
    DMCountONNXEstimator,
    IMAGENET_MEAN,
    IMAGENET_STD,
)
from edge.detection import Detection, DetectionBatch
from edge.fusion.homography import (
    HomographyCalibrator,
    fruin_level_of_service,
    shoelace_area,
)
from edge.fusion.hybrid_estimator import HybridOccupancyEstimator
from edge.fusion.regime_switcher import RegimeAdaptiveController
from edge.telemetry.pipeline import EdgeVisionPipeline
from edge.tracking.bytetrack import ByteTracker, TripwireCounter


class _FakeInput:
    def __init__(self, name: str) -> None:
        self.name = name


class _FakeORTSession:
    def __init__(
        self,
        model_path: str,
        *,
        providers: list[str] | None = None,
        density_map: np.ndarray | None = None,
    ) -> None:
        self.model_path = model_path
        self.providers = providers or []
        self._density_map = (
            density_map
            if density_map is not None
            else np.ones((1, 1, 8, 8), dtype=np.float32) * 0.25
        )
        self.last_feed: dict[str, np.ndarray] | None = None

    def get_inputs(self) -> list[_FakeInput]:
        return [_FakeInput("input")]

    def run(
        self, _output_names: Any, feed: dict[str, np.ndarray]
    ) -> list[np.ndarray]:
        self.last_feed = feed
        return [self._density_map]


def test_dm_count_license_info_and_missing_model_raises(tmp_path: Path) -> None:
    info = DM_COUNT_LICENSE_INFO["dm_count"]
    assert info["upstream"] == "cvlab-stonybrook/DM-Count"
    assert info["code_license"] == "MIT"
    assert "non-commercial research only" in info["weights_license"]

    missing = tmp_path / "missing_dm_count.onnx"
    with pytest.raises(FileNotFoundError):
        DMCountONNXEstimator(missing)


def test_dm_count_preprocessing_and_roi_integration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dummy_onnx = tmp_path / "dm_count.onnx"
    dummy_onnx.write_bytes(b"fake-onnx-header")

    density_map = np.zeros((1, 1, 10, 10), dtype=np.float32)
    density_map[0, 0, 2:6, 2:6] = 1.0  # 16.0 inside [2:6, 2:6]
    density_map[0, 0, 8:10, 8:10] = 2.0  # 8.0 outside ROI

    created_sessions: list[_FakeORTSession] = []

    def _fake_session(
        model_path: str, providers: list[str] | None = None
    ) -> _FakeORTSession:
        sess = _FakeORTSession(
            model_path, providers=providers, density_map=density_map
        )
        created_sessions.append(sess)
        return sess

    monkeypatch.setattr(
        "edge.density.dm_count_onnx.ort.InferenceSession", _fake_session
    )

    estimator = DMCountONNXEstimator(dummy_onnx)
    assert created_sessions[0].providers == ["CPUExecutionProvider"]

    # BGR pixel: B=10, G=128, R=255 -> RGB=(255, 128, 10)
    bgr = np.zeros((20, 20, 3), dtype=np.uint8)
    bgr[:, :] = [10, 128, 255]
    tensor = estimator.preprocess(bgr, is_rgb=False)
    assert tensor.shape == (1, 3, 20, 20)
    assert tensor.dtype == np.float32
    expected_r = (255.0 / 255.0 - IMAGENET_MEAN[0]) / IMAGENET_STD[0]
    expected_g = (128.0 / 255.0 - IMAGENET_MEAN[1]) / IMAGENET_STD[1]
    expected_b = (10.0 / 255.0 - IMAGENET_MEAN[2]) / IMAGENET_STD[2]
    assert np.isclose(tensor[0, 0, 0, 0], expected_r, atol=1e-5)
    assert np.isclose(tensor[0, 1, 0, 0], expected_g, atol=1e-5)
    assert np.isclose(tensor[0, 2, 0, 0], expected_b, atol=1e-5)

    frame = FramePacket(
        camera_id="cam-1",
        source_type="SIMULATED",
        is_simulated=True,
        timestamp_ns=1000,
        width=20,
        height=20,
        frame_data=bgr.tobytes(),
    )
    full_est = estimator.estimate_frame(frame, area_m2=12.0)
    assert full_est.head_count == 24
    assert math.isclose(full_est.density_per_sqm, 2.0, rel_tol=1e-5)

    roi_est = estimator.estimate_frame(
        frame,
        area_m2=8.0,
        roi_polygon=[(2.0, 2.0), (14.0, 2.0), (14.0, 14.0), (2.0, 14.0)],
    )
    assert roi_est.head_count == 16
    assert math.isclose(roi_est.density_per_sqm, 2.0, rel_tol=1e-5)

    uncalibrated_est = estimator.estimate_frame(frame, area_m2=None)
    assert uncalibrated_est.density_per_sqm == 0.0


def test_homography_calibrator_and_fruin_los() -> None:
    uncal = HomographyCalibrator()
    assert not uncal.is_calibrated
    with pytest.raises(RuntimeError):
        uncal.project_point(10.0, 10.0)
    with pytest.raises(RuntimeError):
        uncal.polygon_area_m2([(0, 0), (10, 0), (10, 10)])
    with pytest.raises(RuntimeError):
        uncal.estimate_density_p_m2(10, 20.0)

    # Fewer than 4 points
    with pytest.raises(ValueError):
        HomographyCalibrator([(0, 0), (1, 0), (0, 1)], [(0, 0), (1, 0), (0, 1)])

    # Collinear points
    with pytest.raises(ValueError):
        HomographyCalibrator(
            [(0, 0), (10, 0), (20, 0), (30, 0)],
            [(0, 0), (1, 0), (2, 0), (3, 0)],
        )

    # Known perspective / scale mapping: 100 px = 4.0 m in X, 100 px = 5.0 m in Y
    img_pts = [(0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0)]
    gnd_pts = [(0.0, 0.0), (4.0, 0.0), (4.0, 5.0), (0.0, 5.0)]
    cal = HomographyCalibrator(img_pts, gnd_pts)
    assert cal.is_calibrated

    gx, gy = cal.project_point(50.0, 50.0)
    assert math.isclose(gx, 2.0, abs_tol=1e-4)
    assert math.isclose(gy, 2.5, abs_tol=1e-4)

    area = cal.polygon_area_m2(img_pts)
    assert math.isclose(area, 20.0, abs_tol=1e-4)
    assert math.isclose(shoelace_area(gnd_pts), 20.0, abs_tol=1e-6)
    assert math.isclose(cal.estimate_density_p_m2(15.0, area), 0.75, abs_tol=1e-6)

    assert fruin_level_of_service(0.0) == "A"
    assert fruin_level_of_service(0.30) == "A"
    assert fruin_level_of_service(0.31) == "B"
    assert fruin_level_of_service(0.42) == "B"
    assert fruin_level_of_service(0.43) == "C"
    assert fruin_level_of_service(0.71) == "C"
    assert fruin_level_of_service(0.72) == "D"
    assert fruin_level_of_service(1.07) == "D"
    assert fruin_level_of_service(1.08) == "E"
    assert fruin_level_of_service(2.16) == "E"
    assert fruin_level_of_service(2.17) == "F"
    assert fruin_level_of_service(5.0) == "F"
    with pytest.raises(ValueError):
        fruin_level_of_service(-0.1)


def test_hybrid_kalman_occupancy_estimator() -> None:
    est = HybridOccupancyEstimator(
        initial_estimate=10.0,
        initial_variance=2.0,
        process_noise_q=0.5,
        measurement_noise_r=4.0,
    )
    res1 = est.predict_flow(in_delta=3, out_delta=1, timestamp_ns=100)
    assert math.isclose(res1.estimate, 12.0)
    assert math.isclose(res1.variance, 2.5)
    assert res1.correction_source == "tripwire_flow"
    assert est.last_correction_source == "tripwire_flow"
    assert math.isclose(res1.uncertainty_low, max(0.0, 12.0 - 1.96 * math.sqrt(2.5)))
    assert math.isclose(res1.uncertainty_high, 12.0 + 1.96 * math.sqrt(2.5))

    res2 = est.update_density(20.0, timestamp_ns=200)
    # K = 2.5 / (2.5 + 4.0) = 2.5 / 6.5
    k = 2.5 / 6.5
    expected_x = 12.0 + k * (20.0 - 12.0)
    expected_p = (1.0 - k) * 2.5
    assert math.isclose(res2.estimate, expected_x, rel_tol=1e-6)
    assert math.isclose(res2.variance, expected_p, rel_tol=1e-6)
    assert res2.correction_source == "density_snapshot"
    assert est.last_correction_source == "density_snapshot"

    # Clamping at 0.0 for negative flow and lower uncertainty bound
    est_zero = HybridOccupancyEstimator(initial_estimate=1.0, initial_variance=4.0)
    res_zero = est_zero.predict_flow(in_delta=0, out_delta=5, timestamp_ns=300)
    assert res_zero.estimate == 0.0
    assert res_zero.uncertainty_low == 0.0


def test_regime_adaptive_controller_hysteresis() -> None:
    with pytest.raises(ValueError):
        RegimeAdaptiveController(theta_high=0.5, theta_low=0.5)

    ctrl = RegimeAdaptiveController(
        theta_high=0.72,
        theta_low=0.43,
        frame_budget_ms=50.0,
        window_up=3,
        window_down=2,
    )
    assert ctrl.current_regime == "SPARSE"

    # Transient spike does not switch
    assert ctrl.update(0.85, inference_ms=20.0, timestamp_ns=1) == "SPARSE"
    assert ctrl.update(0.85, inference_ms=20.0, timestamp_ns=2) == "SPARSE"
    assert ctrl.update(0.50, inference_ms=20.0, timestamp_ns=3) == "SPARSE"
    assert len(ctrl.transition_history) == 0

    # 3 consecutive frames >= theta_high switches to DENSE
    assert ctrl.update(0.72, inference_ms=20.0, timestamp_ns=4) == "SPARSE"
    assert ctrl.update(0.80, inference_ms=20.0, timestamp_ns=5) == "SPARSE"
    assert ctrl.update(0.90, inference_ms=20.0, timestamp_ns=6) == "DENSE"
    assert len(ctrl.transition_history) == 1
    assert ctrl.transition_history[0].from_regime == "SPARSE"
    assert ctrl.transition_history[0].to_regime == "DENSE"

    # Hysteresis band (0.55) keeps DENSE
    assert ctrl.update(0.55, inference_ms=20.0, timestamp_ns=7) == "DENSE"
    assert ctrl.update(0.40, inference_ms=20.0, timestamp_ns=8) == "DENSE"
    # Second consecutive <= theta_low within budget switches back to SPARSE
    assert ctrl.update(0.35, inference_ms=20.0, timestamp_ns=9) == "SPARSE"
    assert len(ctrl.transition_history) == 2
    assert ctrl.transition_history[1].to_regime == "SPARSE"


class _StubCamera:
    def __init__(self, frame: FramePacket) -> None:
        self._frame = frame

    def read_frame(self) -> FramePacket:
        return self._frame

    def health(self) -> AdapterHealth:
        return AdapterHealth(
            status="ONLINE",
            fps=10.0,
            latency_ms=5.0,
            last_error=None,
            is_simulated=True,
        )


class _StubDetector:
    def __init__(self, count: int) -> None:
        self._count = count

    def detect(self, frame: FramePacket) -> DetectionBatch:
        dets = tuple(
            Detection(
                x1=float(i * 10),
                y1=10.0,
                x2=float(i * 10 + 8),
                y2=30.0,
                confidence=0.9,
            )
            for i in range(self._count)
        )
        return DetectionBatch(
            camera_id=frame.camera_id,
            timestamp_ns=frame.timestamp_ns,
            is_simulated=frame.is_simulated,
            detections=dets,
        )


def test_edge_vision_pipeline_phase4_integration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dummy_onnx = tmp_path / "dm_count.onnx"
    dummy_onnx.write_bytes(b"fake")
    dmap = np.full((1, 1, 4, 4), 1.0, dtype=np.float32)  # sum = 16.0

    monkeypatch.setattr(
        "edge.density.dm_count_onnx.ort.InferenceSession",
        lambda path, providers=None: _FakeORTSession(
            path, providers=providers, density_map=dmap
        ),
    )

    frame = FramePacket(
        camera_id="cam-p4",
        source_type="SIMULATED",
        is_simulated=True,
        timestamp_ns=5000,
        width=100,
        height=100,
        frame_data=np.zeros((100, 100, 3), dtype=np.uint8).tobytes(),
    )
    cal = HomographyCalibrator(
        [(0, 0), (100, 0), (100, 100), (0, 100)],
        [(0, 0), (4, 0), (4, 5), (0, 5)],
    )
    hybrid = HybridOccupancyEstimator(initial_estimate=16.0, initial_variance=1.0)
    regime = RegimeAdaptiveController(
        theta_high=0.75, theta_low=0.40, window_up=1, window_down=2
    )
    dm_est = DMCountONNXEstimator(dummy_onnx)

    pipeline = EdgeVisionPipeline(
        _StubCamera(frame),
        detector=_StubDetector(count=16),
        tracker=ByteTracker(),
        tripwire=TripwireCounter((0.0, 50.0), (100.0, 50.0)),
        calibrator=cal,
        hybrid_estimator=hybrid,
        regime_controller=regime,
        density_estimator=dm_est,
        roi_polygon=[(0, 0), (100, 0), (100, 100), (0, 100)],
        density_interval_frames=1,
    )
    res = pipeline.step()
    assert res is not None
    # 16 / 20.0 m^2 = 0.80 p/m^2 >= 0.75 -> switches to DENSE on frame 1
    assert res.regime == "DENSE"
    assert res.los == "D"
    assert res.hybrid_result is not None
    assert res.hybrid_result.correction_source == "density_snapshot"
    assert res.event.observation is not None
    assert res.event.observation.total_count == 16
    assert math.isclose(res.event.observation.max_density_per_sqm, 0.80, abs_tol=1e-4)


def test_hybrid_kalman_zero_flow_sudden_jump_and_noisy_snapshots() -> None:
    est = HybridOccupancyEstimator(
        initial_estimate=10.0,
        initial_variance=1.0,
        process_noise_q=0.5,
        measurement_noise_r=9.0,
    )
    # 1. Zero flow and missing density snapshots: estimate stays 10.0, variance grows
    prev_width = est.step(in_delta=0, out_delta=0, density_snapshot=None).uncertainty_high - 10.0
    for _ in range(4):
        res = est.step(in_delta=0, out_delta=0, density_snapshot=None)
        width = res.uncertainty_high - res.estimate
        assert res.estimate == 10.0
        assert width > prev_width
        prev_width = width

    # 2. Sudden occupancy jump: density snapshot at 50.0 pulls estimate up and shrinks variance
    pre_var = est.variance
    jump_res = est.update_density(50.0, timestamp_ns=500)
    assert 10.0 < jump_res.estimate < 50.0
    assert jump_res.variance < pre_var
    assert jump_res.variance >= 1e-9

    # 3. Noisy alternating snapshots with R > Q are smoothed (estimate stays within bounds)
    noisy_est = HybridOccupancyEstimator(
        initial_estimate=30.0, initial_variance=1.0, process_noise_q=0.25, measurement_noise_r=16.0
    )
    for idx, z in enumerate([40.0, 20.0, 40.0, 20.0]):
        out = noisy_est.step(in_delta=0, out_delta=0, density_snapshot=z, timestamp_ns=idx)
    assert 25.0 <= out.estimate <= 35.0


def test_homography_known_physical_distances_and_uncalibrated_guard() -> None:
    uncal = HomographyCalibrator()
    with pytest.raises(RuntimeError):
        uncal.estimate_density_p_m2(10.0, 20.0)

    # Collinear points must be rejected
    with pytest.raises(ValueError, match="collinear"):
        HomographyCalibrator(
            [(0, 0), (10, 10), (20, 20), (30, 30)],
            [(0, 0), (1, 0), (1, 1), (0, 1)],
        )

    # Known 200x160 px image -> 10m x 8m ground rectangle
    cal = HomographyCalibrator(
        [(0, 0), (200, 0), (200, 160), (0, 160)],
        [(0.0, 0.0), (10.0, 0.0), (10.0, 8.0), (0.0, 8.0)],
    )
    area = cal.polygon_area_m2([(0, 0), (200, 0), (200, 160), (0, 160)])
    assert math.isclose(area, 80.0, rel_tol=1e-5)

    p0 = cal.project_point(0, 0)
    p1 = cal.project_point(200, 0)
    dist = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    assert math.isclose(dist, 10.0, rel_tol=1e-5)
    mid = cal.project_point(100, 80)
    assert math.isclose(mid[0], 5.0, abs_tol=1e-4)
    assert math.isclose(mid[1], 4.0, abs_tol=1e-4)
    assert math.isclose(cal.estimate_density_p_m2(40.0, area), 0.5, rel_tol=1e-5)
