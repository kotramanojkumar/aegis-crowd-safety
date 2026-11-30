"""Phase 5 unit tests for danger-zone detection, dwell debounce, water-edge density, and physics congestion."""

from __future__ import annotations

import pytest

from edge.detection import Detection
from edge.fusion.danger_zones import (
    DangerZoneConfig,
    DangerZoneMonitor,
    PhysicsCongestionDetector,
    point_in_polygon,
)
from edge.fusion.homography import HomographyCalibrator
from edge.tracking import Track

_SEC = 1_000_000_000


def _make_track(
    track_id: int,
    *,
    x1: float = 0.0,
    y1: float = 0.0,
    x2: float = 10.0,
    y2: float = 20.0,
    vx: float = 0.0,
    vy: float = 0.0,
) -> Track:
    return Track(
        track_id=track_id,
        detection=Detection(x1=x1, y1=y1, x2=x2, y2=y2, confidence=0.95),
        vx=vx,
        vy=vy,
    )


def test_point_in_polygon_accuracy() -> None:
    square = ((0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0))
    assert point_in_polygon((5.0, 5.0), square) is True
    assert point_in_polygon((0.0, 5.0), square) is True  # on edge
    assert point_in_polygon((10.0, 10.0), square) is True  # on vertex
    assert point_in_polygon((10.1, 5.0), square) is False
    assert point_in_polygon((-1.0, -1.0), square) is False

    # Concave L-shaped polygon
    l_shape = (
        (0.0, 0.0),
        (6.0, 0.0),
        (6.0, 2.0),
        (2.0, 2.0),
        (2.0, 6.0),
        (0.0, 6.0),
    )
    assert point_in_polygon((1.0, 1.0), l_shape) is True
    assert point_in_polygon((1.0, 5.0), l_shape) is True
    assert point_in_polygon((4.0, 4.0), l_shape) is False  # inside concave cutout


def test_dwell_debounce_two_seconds() -> None:
    zone = DangerZoneConfig(
        zone_id="restricted-gate",
        zone_type="restricted",
        polygon_ground_xy=((0.0, 0.0), (5.0, 0.0), (5.0, 5.0), (0.0, 5.0)),
        dwell_seconds=2.0,
        cooldown_seconds=30.0,
        is_simulated=True,
    )
    monitor = DangerZoneMonitor([zone])
    track = _make_track(101)
    pts = {101: (2.5, 2.5)}

    t0 = 100 * _SEC
    assert monitor.update(t0, [track], ground_points=pts) == []
    # 1.5s inside -> must NOT fire
    assert monitor.update(t0 + int(1.5 * _SEC), [track], ground_points=pts) == []

    # 2.1s continuous presence -> fires once
    alerts = monitor.update(t0 + int(2.1 * _SEC), [track], ground_points=pts)
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.zone_id == "restricted-gate"
    assert alert.zone_type == "restricted"
    assert alert.trigger_source == "foot_point_intrusion"
    assert alert.severity == "warning"
    assert alert.track_id == 101
    assert alert.dwell_seconds == pytest.approx(2.1)
    assert alert.is_simulated is True

    # Leaving resets continuous dwell timer
    zone_reset = DangerZoneConfig(
        zone_id="z2",
        zone_type="danger",
        polygon_ground_xy=((0.0, 0.0), (5.0, 0.0), (5.0, 5.0), (0.0, 5.0)),
        dwell_seconds=2.0,
        cooldown_seconds=0.0,
    )
    monitor2 = DangerZoneMonitor([zone_reset])
    assert monitor2.update(t0, [track], ground_points={101: (2.0, 2.0)}) == []
    assert monitor2.update(t0 + int(1.5 * _SEC), [track], ground_points={101: (2.0, 2.0)}) == []
    # Step outside at 1.8s
    assert monitor2.update(t0 + int(1.8 * _SEC), [track], ground_points={101: (8.0, 8.0)}) == []
    # Re-enter at 2.0s; at 3.5s (only 1.5s since re-entry) must NOT fire
    assert monitor2.update(t0 + int(2.0 * _SEC), [track], ground_points={101: (2.0, 2.0)}) == []
    assert monitor2.update(t0 + int(3.5 * _SEC), [track], ground_points={101: (2.0, 2.0)}) == []


def test_per_zone_cooldown_suppresses_duplicates_and_re_arms() -> None:
    zone = DangerZoneConfig(
        zone_id="hazard-pit",
        zone_type="danger",
        polygon_ground_xy=((0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)),
        dwell_seconds=2.0,
        cooldown_seconds=30.0,
    )
    monitor = DangerZoneMonitor([zone])
    t1 = _make_track(1)
    t2 = _make_track(2)
    pts = {1: (1.0, 1.0), 2: (2.0, 2.0)}

    t0 = 1_000 * _SEC
    assert monitor.update(t0, [t1, t2], ground_points=pts) == []

    # At 2.1s, only ONE alert should fire for the zone (per-zone cooldown suppresses track 2)
    first = monitor.update(t0 + int(2.1 * _SEC), [t1, t2], ground_points=pts)
    assert len(first) == 1
    assert first[0].severity == "critical"

    # Within 30s cooldown (e.g. +15s and +29s from first alert) -> suppressed
    assert monitor.update(t0 + int(17.1 * _SEC), [t1, t2], ground_points=pts) == []
    assert monitor.update(t0 + int(32.0 * _SEC), [t1, t2], ground_points=pts) == []

    # After 30s cooldown expires (>= 2.1 + 30.0 = 32.1s) -> fires again once
    second = monitor.update(t0 + int(32.2 * _SEC), [t1, t2], ground_points=pts)
    assert len(second) == 1
    assert second[0].zone_id == "hazard-pit"


def test_water_edge_density_trigger_with_empty_tracks() -> None:
    zone = DangerZoneConfig(
        zone_id="ghat-water-edge",
        zone_type="water_edge",
        polygon_ground_xy=((0.0, 0.0), (10.0, 0.0), (10.0, 3.0), (0.0, 3.0)),
        dwell_seconds=2.0,
        cooldown_seconds=30.0,
        water_density_threshold=0.72,
    )
    monitor = DangerZoneMonitor([zone])
    t0 = 500 * _SEC

    # Below threshold -> does not trigger
    assert (
        monitor.update(
            t0,
            tracks=[],
            zone_densities_p_m2={"ghat-water-edge": 0.50},
        )
        == []
    )

    # Above threshold, but only 1.5s -> does not trigger yet
    assert (
        monitor.update(
            t0 + _SEC,
            tracks=[],
            zone_densities_p_m2={"ghat-water-edge": 0.85},
        )
        == []
    )
    assert (
        monitor.update(
            t0 + int(2.5 * _SEC),
            tracks=[],
            zone_densities_p_m2={"ghat-water-edge": 0.85},
        )
        == []
    )

    # Sustained >= 2.0s (at t0 + 3.1s -> 2.1s since breach started at t0 + 1s) -> triggers!
    alerts = monitor.update(
        t0 + int(3.1 * _SEC),
        tracks=[],
        zone_densities_p_m2={"ghat-water-edge": 0.90},
    )
    assert len(alerts) == 1
    alert = alerts[0]
    assert alert.zone_id == "ghat-water-edge"
    assert alert.zone_type == "water_edge"
    assert alert.trigger_source == "water_edge_density"
    assert alert.severity == "critical"
    assert alert.track_id is None
    assert alert.density_p_m2 == pytest.approx(0.90)
    assert alert.dwell_seconds == pytest.approx(2.1)


def test_homography_calibrator_projection_and_uncalibrated_guard() -> None:
    zone = DangerZoneConfig(
        zone_id="calibrated-zone",
        zone_type="danger",
        polygon_ground_xy=((1.0, 1.0), (4.0, 1.0), (4.0, 4.0), (1.0, 4.0)),
        dwell_seconds=1.0,
        cooldown_seconds=10.0,
    )
    monitor = DangerZoneMonitor([zone])
    # Foot-point of Detection(190, 100, 210, 200) is (200, 200)
    track = _make_track(7, x1=190.0, y1=100.0, x2=210.0, y2=200.0)

    # Uncalibrated calibrator must be rejected
    uncal = HomographyCalibrator()
    with pytest.raises(RuntimeError):
        monitor.update(10 * _SEC, [track], calibrator=uncal)

    # Calibrated 100 px == 1 m scaling homography: (200, 200) -> (2.0, 2.0) inside zone
    cal = HomographyCalibrator(
        image_points=[(0.0, 0.0), (500.0, 0.0), (500.0, 500.0), (0.0, 500.0)],
        ground_points=[(0.0, 0.0), (5.0, 0.0), (5.0, 5.0), (0.0, 5.0)],
    )
    assert monitor.update(10 * _SEC, [track], calibrator=cal) == []
    alerts = monitor.update(12 * _SEC, [track], calibrator=cal)
    assert len(alerts) == 1
    assert alerts[0].track_id == 7


def test_physics_congestion_detector_laminar_vs_turbulent_and_opposing() -> None:
    detector = PhysicsCongestionDetector(
        pressure_threshold=0.5,
        conflict_threshold=0.25,
        density_trend_threshold=0.2,
    )

    # Smooth laminar flow: all moving at (1.2, 0.0), steady density 1.0 p/m^2
    laminar_tracks = [_make_track(i, vx=1.2, vy=0.0) for i in range(6)]
    t0 = 10 * _SEC
    assert detector.update("corridor-a", t0, laminar_tracks, density_p_m2=1.0) is None
    assert (
        detector.update("corridor-a", t0 + _SEC, laminar_tracks, density_p_m2=1.0)
        is None
    )

    # High crowd pressure + opposing flow conflict
    turbulent_tracks = [
        _make_track(1, vx=2.0, vy=0.0),
        _make_track(2, vx=-1.5, vy=0.0),
        _make_track(3, vx=0.2, vy=0.0),
        _make_track(4, vx=-0.3, vy=0.0),
    ]
    warning = detector.update(
        "corridor-a",
        t0 + 2 * _SEC,
        turbulent_tracks,
        density_p_m2=2.0,
        is_simulated=True,
    )
    assert warning is not None
    assert warning.zone_id == "corridor-a"
    assert warning.is_simulated is True
    assert warning.flow_conflict_ratio > 0.25
    assert warning.crowd_pressure >= 0.5
    assert warning.density_trend == pytest.approx(1.0)
    assert "crowd_pressure" in warning.triggered_reasons
    assert "flow_conflict_ratio" in warning.triggered_reasons
    assert "density_trend" in warning.triggered_reasons
    assert warning.severity == "critical"
