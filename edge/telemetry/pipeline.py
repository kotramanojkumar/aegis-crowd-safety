"""RAM-only edge computer vision pipeline and CPU-aware frame scheduler.

Wires CameraAdapter -> BoundedFrameQueue -> Detector -> ByteTracker ->
TripwireCounter -> TelemetryEvent with zero disk persistence.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import time

import psutil

from edge.camera_adapters.base import AdapterHealth, CameraAdapter, FramePacket
from edge.density import DensityEstimate
from edge.detection import DetectionBatch, Detector
from edge.detection.yolox_onnx import YOLOXNanoDetector
from edge.fusion import FusedObservation
from edge.telemetry import TelemetryEvent, TelemetryPublisher
from edge.tracking import TrackingBatch
from edge.tracking.bytetrack import ByteTracker, TripwireCounter


@dataclass(frozen=True, slots=True)
class ResourceSnapshot:
    """Measured process CPU, RSS memory, and latency snapshot."""

    cpu_percent: float
    memory_mb: float
    inference_ms: float
    frame_time_ms: float


class BoundedFrameQueue:
    """In-memory bounded FIFO frame queue that drops oldest frames on overflow."""

    def __init__(self, max_size: int = 4) -> None:
        if max_size < 1:
            raise ValueError("max_size must be >= 1")
        self._queue: deque[FramePacket] = deque(maxlen=max_size)
        self._max_size = int(max_size)
        self._dropped_frames = 0

    @property
    def max_size(self) -> int:
        return self._max_size

    @property
    def dropped_frames(self) -> int:
        return self._dropped_frames

    def __len__(self) -> int:
        return len(self._queue)

    def push(self, frame: FramePacket) -> None:
        if len(self._queue) >= self._max_size:
            self._queue.popleft()
            self._dropped_frames += 1
        self._queue.append(frame)

    def pop(self) -> FramePacket | None:
        if not self._queue:
            return None
        return self._queue.popleft()


class CPUAwareScheduler:
    """Tracks inference latency and process CPU/memory to throttle overruns."""

    def __init__(
        self,
        *,
        frame_budget_ms: float = 100.0,
        max_cpu_percent: float = 95.0,
    ) -> None:
        if frame_budget_ms <= 0.0:
            raise ValueError("frame_budget_ms must be > 0")
        self._frame_budget_ms = float(frame_budget_ms)
        self._max_cpu_percent = float(max_cpu_percent)
        self._process = psutil.Process()
        # Prime non-blocking CPU percent measurement.
        self._process.cpu_percent(interval=None)
        self._cooldown_frames = 0
        self._skipped_frames = 0
        self._processed_frames = 0
        self._last_snapshot = ResourceSnapshot(
            cpu_percent=0.0,
            memory_mb=self._read_memory_mb(),
            inference_ms=0.0,
            frame_time_ms=0.0,
        )

    def _read_memory_mb(self) -> float:
        return float(self._process.memory_info().rss) / (1024.0 * 1024.0)

    @property
    def frame_budget_ms(self) -> float:
        return self._frame_budget_ms

    @property
    def skipped_frames(self) -> int:
        return self._skipped_frames

    @property
    def processed_frames(self) -> int:
        return self._processed_frames

    @property
    def last_snapshot(self) -> ResourceSnapshot:
        return self._last_snapshot

    def should_process(self) -> bool:
        """Return False and record a skipped frame when throttled."""
        if self._cooldown_frames > 0:
            self._cooldown_frames -= 1
            self._skipped_frames += 1
            return False
        return True

    def record_frame(
        self,
        *,
        frame_time_ms: float,
        inference_ms: float,
    ) -> ResourceSnapshot:
        """Record measured latency and sample psutil CPU/RSS memory."""
        raw_cpu_pct = float(self._process.cpu_percent(interval=None))
        cpu_cores = max(1, psutil.cpu_count(logical=True) or 1)
        cpu_pct = raw_cpu_pct / float(cpu_cores)
        mem_mb = self._read_memory_mb()
        self._processed_frames += 1

        if frame_time_ms > self._frame_budget_ms or cpu_pct > self._max_cpu_percent:
            overrun = max(1, int(frame_time_ms // self._frame_budget_ms))
            self._cooldown_frames = max(self._cooldown_frames, overrun)

        self._last_snapshot = ResourceSnapshot(
            cpu_percent=cpu_pct,
            memory_mb=mem_mb,
            inference_ms=float(inference_ms),
            frame_time_ms=float(frame_time_ms),
        )
        return self._last_snapshot


@dataclass(frozen=True, slots=True)
class PipelineStepResult:
    """In-memory result emitted by a single EdgeVisionPipeline step."""

    event: TelemetryEvent
    detections: DetectionBatch
    tracking: TrackingBatch
    fps: float
    inference_ms: float
    cpu_percent: float
    memory_mb: float
    skipped_frames: int
    in_count: int
    out_count: int


class EdgeVisionPipeline:
    """RAM-only CameraAdapter -> Detector -> ByteTracker -> TelemetryEvent pipeline."""

    def __init__(
        self,
        camera: CameraAdapter,
        *,
        detector: Detector | None = None,
        model_path: str | None = None,
        tracker: ByteTracker | None = None,
        tripwire: TripwireCounter | None = None,
        scheduler: CPUAwareScheduler | None = None,
        publisher: TelemetryPublisher | None = None,
        frame_queue: BoundedFrameQueue | None = None,
        zone_id: str = "zone-default",
        zone_area_sqm: float = 25.0,
    ) -> None:
        if detector is None:
            if model_path is None:
                raise ValueError("Either detector or model_path must be provided")
            detector = YOLOXNanoDetector(model_path)
        if zone_area_sqm <= 0.0:
            raise ValueError("zone_area_sqm must be > 0")

        self._camera = camera
        self._detector = detector
        self._tracker = tracker if tracker is not None else ByteTracker()
        self._tripwire = tripwire
        self._scheduler = (
            scheduler if scheduler is not None else CPUAwareScheduler()
        )
        self._publisher = publisher
        self._frame_queue = (
            frame_queue if frame_queue is not None else BoundedFrameQueue()
        )
        self._zone_id = zone_id
        self._zone_area_sqm = float(zone_area_sqm)
        self._last_step_ns: int | None = None

    @property
    def scheduler(self) -> CPUAwareScheduler:
        return self._scheduler

    @property
    def frame_queue(self) -> BoundedFrameQueue:
        return self._frame_queue

    def step(self) -> PipelineStepResult | None:
        """Read one RAM frame, run inference/tracking if within budget, emit telemetry."""
        raw_frame = self._camera.read_frame()
        if raw_frame is None:
            return None

        self._frame_queue.push(raw_frame)
        if not self._scheduler.should_process():
            return None

        frame = self._frame_queue.pop()
        if frame is None:
            return None

        step_start_ns = time.perf_counter_ns()
        infer_start_ns = time.perf_counter_ns()
        detections = self._detector.detect(frame)
        infer_end_ns = time.perf_counter_ns()

        tracking = self._tracker.update(detections)

        in_count = 0
        out_count = 0
        if self._tripwire is not None:
            in_count, out_count = self._tripwire.update(tracking)

        step_end_ns = time.perf_counter_ns()
        inference_ms = (infer_end_ns - infer_start_ns) / 1_000_000.0
        frame_time_ms = (step_end_ns - step_start_ns) / 1_000_000.0

        if self._last_step_ns is None:
            fps = 1000.0 / max(frame_time_ms, 1e-3)
        else:
            delta_s = (step_end_ns - self._last_step_ns) / 1_000_000_000.0
            fps = 1.0 / max(delta_s, 1e-6)
        self._last_step_ns = step_end_ns

        resources = self._scheduler.record_frame(
            frame_time_ms=frame_time_ms,
            inference_ms=inference_ms,
        )

        cam_health = self._camera.health()
        health = AdapterHealth(
            status=cam_health.status,
            fps=fps,
            latency_ms=inference_ms,
            last_error=cam_health.last_error,
            is_simulated=frame.is_simulated,
        )
        head_count = len(tracking.tracks)
        density = DensityEstimate(
            camera_id=frame.camera_id,
            timestamp_ns=frame.timestamp_ns,
            is_simulated=frame.is_simulated,
            head_count=head_count,
            density_per_sqm=head_count / self._zone_area_sqm,
        )
        observation = FusedObservation(
            zone_id=self._zone_id,
            timestamp_ns=frame.timestamp_ns,
            is_simulated=frame.is_simulated,
            total_count=density.head_count,
            max_density_per_sqm=density.density_per_sqm,
            contributing_cameras=(frame.camera_id,),
        )
        event = TelemetryEvent(
            camera_id=frame.camera_id,
            source_type=frame.source_type,
            is_simulated=frame.is_simulated,
            timestamp_ns=frame.timestamp_ns,
            health=health,
            observation=observation,
        )

        if self._publisher is not None:
            self._publisher.publish(event)

        return PipelineStepResult(
            event=event,
            detections=detections,
            tracking=tracking,
            fps=fps,
            inference_ms=inference_ms,
            cpu_percent=resources.cpu_percent,
            memory_mb=resources.memory_mb,
            skipped_frames=self._scheduler.skipped_frames,
            in_count=in_count,
            out_count=out_count,
        )


__all__ = [
    "BoundedFrameQueue",
    "CPUAwareScheduler",
    "EdgeVisionPipeline",
    "PipelineStepResult",
    "ResourceSnapshot",
]
