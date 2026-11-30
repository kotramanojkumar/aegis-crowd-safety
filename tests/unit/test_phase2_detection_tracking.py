"""Phase 2 unit tests for YOLOX-Nano ONNX, ByteTrack, and EdgeVisionPipeline."""

from __future__ import annotations

import math
from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import onnxruntime as ort
import pytest

from edge.camera_adapters.base import FramePacket
from edge.camera_adapters.simulated import SimulatedCameraAdapter
from edge.detection import Detection, DetectionBatch
from edge.detection.yolox_onnx import YOLOX_LICENSE_INFO, YOLOXNanoDetector
from edge.telemetry import TelemetryEvent
from edge.telemetry.pipeline import (
    BoundedFrameQueue,
    CPUAwareScheduler,
    EdgeVisionPipeline,
)
from edge.tracking.bytetrack import (
    BYTE_TRACK_LICENSE,
    ByteTracker,
    TripwireCounter,
    extract_foot_point,
)


def _make_dummy_onnx_file(tmp_path: Path) -> Path:
    model_file = tmp_path / "yolox_nano.onnx"
    model_file.write_bytes(b"dummy-onnx-placeholder")
    return model_file


def _make_yolox_raw_output(
    predictions: list[tuple[int, float, float, float, float, float, int]],
    num_classes: int = 80,
) -> np.ndarray:
    """Build (1, 3549, 5 + num_classes) raw YOLOX tensor for 416x416 strides (8,16,32).

    Each item in predictions is:
    (anchor_idx, tx, ty, tw, th, obj_conf, class_id)
    """
    total_anchors = (52 * 52) + (26 * 26) + (13 * 13)
    raw = np.zeros((1, total_anchors, 5 + num_classes), dtype=np.float32)
    for anchor_idx, tx, ty, tw, th, obj_conf, class_id in predictions:
        raw[0, anchor_idx, 0] = tx
        raw[0, anchor_idx, 1] = ty
        raw[0, anchor_idx, 2] = tw
        raw[0, anchor_idx, 3] = th
        raw[0, anchor_idx, 4] = obj_conf
        raw[0, anchor_idx, 5 + class_id] = 0.95
    return raw


def test_yolox_license_and_ort_providers() -> None:
    assert YOLOX_LICENSE_INFO["yolox"]["upstream"] == "Megvii-BaseDetection/YOLOX"
    assert YOLOX_LICENSE_INFO["yolox"]["license"] == "Apache-2.0"
    assert YOLOX_LICENSE_INFO["onnxruntime"]["license"] == "MIT"
    providers = ort.get_available_providers()
    assert "CPUExecutionProvider" in providers


def test_yolox_missing_model_raises_file_not_found(tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.onnx"
    with pytest.raises(FileNotFoundError):
        YOLOXNanoDetector(missing)


def test_yolox_preprocess_letterbox_and_swap_rb(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_file = _make_dummy_onnx_file(tmp_path)
    mock_session = MagicMock()
    mock_input = MagicMock()
    mock_input.name = "images"
    mock_session.get_inputs.return_value = [mock_input]
    monkeypatch.setattr(ort, "InferenceSession", lambda *a, **kw: mock_session)

    detector = YOLOXNanoDetector(model_file, swap_rb=True)
    # 640x360 BGR image: blue=10, green=20, red=200
    bgr = np.zeros((360, 640, 3), dtype=np.uint8)
    bgr[:, :, 0] = 10
    bgr[:, :, 1] = 20
    bgr[:, :, 2] = 200

    tensor, scale = detector.preprocess(bgr)
    assert tensor.shape == (1, 3, 416, 416)
    assert tensor.dtype == np.float32
    assert math.isclose(scale, 416.0 / 640.0, rel_tol=1e-6)
    # After swap_rb, channel 0 is Red (200) and channel 2 is Blue (10)
    assert math.isclose(float(tensor[0, 0, 10, 10]), 200.0, abs_tol=1.0)
    assert math.isclose(float(tensor[0, 2, 10, 10]), 10.0, abs_tol=1.0)
    # Letterbox bottom padding uses 114
    assert math.isclose(float(tensor[0, 0, 400, 10]), 114.0, abs_tol=1e-3)


def test_yolox_grid_decode_person_filter_and_nms(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    model_file = _make_dummy_onnx_file(tmp_path)
    # Anchor 0 is stride 8, grid (0, 0).
    # Anchor 100 is stride 8, grid (48, 1) -> far away.
    # Anchor 200 is non-person (class_id=2, car) -> must be filtered out.
    # Anchor 1 overlaps heavily with anchor 0 -> suppressed by NMS.
    raw = _make_yolox_raw_output(
        [
            (0, 2.0, 2.0, math.log(4.0), math.log(8.0), 0.90, 0),
            (1, 1.1, 2.0, math.log(4.0), math.log(8.0), 0.70, 0),
            (100, 0.5, 0.5, math.log(3.0), math.log(6.0), 0.85, 0),
            (200, 0.5, 0.5, math.log(5.0), math.log(5.0), 0.99, 2),
        ]
    )

    mock_session = MagicMock()
    mock_input = MagicMock()
    mock_input.name = "images"
    mock_session.get_inputs.return_value = [mock_input]
    mock_session.run.return_value = [raw]
    monkeypatch.setattr(ort, "InferenceSession", lambda *a, **kw: mock_session)

    detector = YOLOXNanoDetector(model_file, conf_threshold=0.3, nms_threshold=0.45)
    frame_img = np.zeros((416, 416, 3), dtype=np.uint8)
    packet = FramePacket(
        camera_id="cam-01",
        source_type="USB",
        is_simulated=False,
        timestamp_ns=12345,
        width=416,
        height=416,
        frame_data=frame_img.tobytes(),
    )

    batch = detector.detect(packet)
    assert isinstance(batch, DetectionBatch)
    assert batch.camera_id == "cam-01"
    assert batch.is_simulated is False
    assert len(batch.detections) == 2
    assert all(d.label == "person" for d in batch.detections)
    assert batch.detections[0].confidence > batch.detections[1].confidence
    # Anchor 0: cx=(0+2)*8=16, cy=(0+2)*8=16, w=32, h=64 => (0, 0, 32, 64)
    assert math.isclose(batch.detections[0].x1, 0.0, abs_tol=1e-3)
    assert math.isclose(batch.detections[0].x2, 32.0, abs_tol=1e-3)
    assert math.isclose(batch.detections[0].y2, 48.0, abs_tol=1e-3)


def test_bytetrack_two_stage_recovery_foot_point_and_purge() -> None:
    assert BYTE_TRACK_LICENSE == "MIT"
    tracker = ByteTracker(track_thresh=0.5, low_thresh=0.1, max_time_lost=2)

    # Frame 1: high confidence detection
    det1 = Detection(x1=100.0, y1=100.0, x2=140.0, y2=200.0, confidence=0.9)
    assert extract_foot_point(det1) == (120.0, 200.0)
    b1 = tracker.update(
        DetectionBatch("cam", 1, True, (det1,))
    )
    assert len(b1.tracks) == 1
    tid = b1.tracks[0].track_id

    # Frame 2: occluded low-confidence detection (0.2 < 0.5) recovered via Stage 2
    det2_low = Detection(x1=102.0, y1=102.0, x2=142.0, y2=202.0, confidence=0.2)
    b2 = tracker.update(
        DetectionBatch("cam", 2, True, (det2_low,))
    )
    assert len(b2.tracks) == 1
    assert b2.tracks[0].track_id == tid

    # Frames 3, 4, 5: no detections -> exceeds max_time_lost=2 and is purged
    for ts in (3, 4, 5):
        empty = tracker.update(DetectionBatch("cam", ts, True, ()))
        assert len(empty.tracks) == 0

    # Frame 6: detection reappears -> must receive a new temporary track_id
    b6 = tracker.update(
        DetectionBatch("cam", 6, True, (det1,))
    )
    assert len(b6.tracks) == 1
    assert b6.tracks[0].track_id > tid


def test_tripwire_signed_crossing_and_duplicate_prevention() -> None:
    tracker = ByteTracker()
    # Horizontal tripwire at y=150 from x=0 to x=300
    counter = TripwireCounter(p1=(0.0, 150.0), p2=(300.0, 150.0))

    # Track 1 moves smoothly across y=150 (135 -> 145 -> 158),
    # then jitters back across (145 -> 160); must NOT double count same track_id.
    y2_sequence = [135.0, 145.0, 158.0, 145.0, 160.0]
    track_ids: set[int] = set()
    for idx, y2 in enumerate(y2_sequence):
        det = Detection(x1=100.0, y1=y2 - 80.0, x2=140.0, y2=y2, confidence=0.9)
        t_batch = tracker.update(DetectionBatch("cam", idx + 1, True, (det,)))
        assert len(t_batch.tracks) == 1
        track_ids.add(t_batch.tracks[0].track_id)
        counter.update(t_batch)

    assert len(track_ids) == 1
    assert counter.in_count == 1
    assert counter.out_count == 0
    assert counter.net_count == 1


def test_pipeline_with_simulated_camera_and_cpu_scheduler(
    tmp_path: Path,
) -> None:
    cam = SimulatedCameraAdapter(camera_id="sim-phase2", width=320, height=240)
    cam.open()

    class StubPersonDetector:
        def detect(self, frame: FramePacket) -> DetectionBatch:
            return DetectionBatch(
                camera_id=frame.camera_id,
                timestamp_ns=frame.timestamp_ns,
                is_simulated=frame.is_simulated,
                detections=(
                    Detection(x1=50.0, y1=60.0, x2=90.0, y2=160.0, confidence=0.88),
                ),
            )

    published: list[TelemetryEvent] = []

    class RecordingPublisher:
        def publish(self, event: TelemetryEvent) -> None:
            published.append(event)

    scheduler = CPUAwareScheduler(frame_budget_ms=50.0)
    pipeline = EdgeVisionPipeline(
        camera=cam,
        detector=StubPersonDetector(),
        tracker=ByteTracker(),
        tripwire=TripwireCounter((0.0, 150.0), (320.0, 150.0)),
        scheduler=scheduler,
        publisher=RecordingPublisher(),
        frame_queue=BoundedFrameQueue(max_size=2),
        zone_id="gate-a",
        zone_area_sqm=20.0,
    )

    before_files = list(tmp_path.rglob("*"))
    result = pipeline.step()
    after_files = list(tmp_path.rglob("*"))
    cam.close()

    assert result is not None
    assert before_files == after_files == []
    assert isinstance(result.event, TelemetryEvent)
    assert result.event.is_simulated is True
    assert result.event.health.is_simulated is True
    assert result.event.observation is not None
    assert result.event.observation.is_simulated is True
    assert result.event.observation.total_count == 1
    assert result.memory_mb > 0.0
    assert result.cpu_percent >= 0.0
    assert result.fps > 0.0
    assert result.inference_ms >= 0.0
    assert len(published) == 1

    # Verify scheduler skips frames when frame_time_ms exceeds frame_budget_ms.
    scheduler.record_frame(frame_time_ms=120.0, inference_ms=110.0)
    assert scheduler.should_process() is False
    assert scheduler.skipped_frames == 1


def test_bytetrack_deterministic_identity_continuity_across_frames() -> None:
    tracker = ByteTracker(track_thresh=0.5, low_thresh=0.1)
    seen_ids_per_step: list[tuple[int, int]] = []

    for step in range(6):
        # Person A moves right; Person B moves left (well separated)
        ax1 = 20.0 + step * 10.0
        bx1 = 300.0 - step * 10.0
        batch = DetectionBatch(
            camera_id="det-cam",
            timestamp_ns=(step + 1) * 1_000_000,
            is_simulated=True,
            detections=(
                Detection(x1=ax1, y1=50.0, x2=ax1 + 40.0, y2=150.0, confidence=0.9),
                Detection(x1=bx1, y1=60.0, x2=bx1 + 40.0, y2=160.0, confidence=0.88),
            ),
        )
        tracks = sorted(tracker.update(batch).tracks, key=lambda t: t.detection.x1)
        assert len(tracks) == 2
        seen_ids_per_step.append((tracks[0].track_id, tracks[1].track_id))

    assert len(set(seen_ids_per_step)) == 1


def test_tripwire_entry_exit_direction_and_duplicate_prevention() -> None:
    tracker = ByteTracker(track_thresh=0.5, low_thresh=0.1)
    counter = TripwireCounter((0.0, 150.0), (400.0, 150.0))

    # Track A crosses y=150 downward (entry), then dwells/oscillates below y=150.
    # Track B crosses y=150 upward (exit).
    frames_y = [
        (135.0, 165.0),  # step 0: A above, B below
        (165.0, 135.0),  # step 1: A crosses entry (+1 in), B crosses exit (+1 out)
        (170.0, 130.0),  # step 2: no crossing
        (160.0, 140.0),  # step 3: no crossing (duplicate prevention)
    ]
    for step, (ay2, by2) in enumerate(frames_y):
        batch = DetectionBatch(
            camera_id="trip-cam",
            timestamp_ns=(step + 1) * 1_000_000,
            is_simulated=True,
            detections=(
                Detection(x1=50.0, y1=ay2 - 80.0, x2=90.0, y2=ay2, confidence=0.9),
                Detection(x1=220.0, y1=by2 - 80.0, x2=260.0, y2=by2, confidence=0.9),
            ),
        )
        counter.update(tracker.update(batch))

    assert counter.in_count == 1
    assert counter.out_count == 1
    assert counter.net_count == 0
