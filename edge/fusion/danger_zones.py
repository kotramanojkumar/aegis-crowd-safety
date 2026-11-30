"""Phase 5 danger-zone intrusion, water-edge density, and physics congestion detection.

All spatial checks operate strictly on calibrated ground-plane metric coordinates
(x_m, y_m) obtained from HomographyCalibrator.project_point(...) — never camera GPS
as a person's location. Track IDs are ephemeral and non-biometric. Congestion early
warnings use deterministic physics indicators only (zero learned anomaly detection).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal, Mapping, Sequence

from edge.detection import Detection
from edge.fusion.homography import HomographyCalibrator
from edge.tracking import Track

ZoneType = Literal["restricted", "danger", "water_edge"]
TriggerSource = Literal["foot_point_intrusion", "water_edge_density"]
AlertSeverity = Literal["warning", "critical"]

_VALID_ZONE_TYPES: tuple[ZoneType, ...] = ("restricted", "danger", "water_edge")


@dataclass(frozen=True, slots=True)
class DangerZoneConfig:
    """Configuration for a ground-plane danger, restricted, or water-edge zone."""

    zone_id: str
    zone_type: ZoneType
    polygon_ground_xy: tuple[tuple[float, float], ...]
    dwell_seconds: float = 2.0
    cooldown_seconds: float = 30.0
    water_density_threshold: float = 0.72
    is_simulated: bool = False

    def __post_init__(self) -> None:
        if not self.zone_id:
            raise ValueError("zone_id must be a non-empty string")
        if self.zone_type not in _VALID_ZONE_TYPES:
            raise ValueError(
                f"zone_type must be one of {_VALID_ZONE_TYPES}, got {self.zone_type!r}"
            )
        if len(self.polygon_ground_xy) < 3:
            raise ValueError("polygon_ground_xy must have at least 3 vertices")
        if not math.isfinite(self.dwell_seconds) or self.dwell_seconds < 0.0:
            raise ValueError("dwell_seconds must be a finite number >= 0")
        if not math.isfinite(self.cooldown_seconds) or self.cooldown_seconds < 0.0:
            raise ValueError("cooldown_seconds must be a finite number >= 0")
        if (
            not math.isfinite(self.water_density_threshold)
            or self.water_density_threshold < 0.0
        ):
            raise ValueError("water_density_threshold must be a finite number >= 0")


@dataclass(frozen=True, slots=True)
class DangerZoneAlert:
    """Alert emitted when a danger zone intrusion or water-edge density breach persists."""

    zone_id: str
    zone_type: ZoneType
    trigger_source: TriggerSource
    severity: AlertSeverity
    track_id: int | None
    dwell_seconds: float
    density_p_m2: float | None
    is_simulated: bool
    timestamp_ns: int


@dataclass(frozen=True, slots=True)
class PhysicsIndicators:
    """Deterministic crowd physics metrics computed over tracked velocities and density."""

    mean_speed: float
    speed_variance: float
    flow_conflict_ratio: float
    crowd_pressure: float
    density_trend: float


@dataclass(frozen=True, slots=True)
class CongestionEarlyWarning:
    """Explainable physics-based congestion early warning."""

    zone_id: str
    timestamp_ns: int
    is_simulated: bool
    density_p_m2: float
    mean_speed: float
    speed_variance: float
    flow_conflict_ratio: float
    crowd_pressure: float
    density_trend: float
    triggered_reasons: tuple[str, ...]
    severity: AlertSeverity


def _point_on_segment(
    px: float,
    py: float,
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    tol: float = 1e-12,
) -> bool:
    """Return True if (px, py) lies on the closed segment [(x1, y1), (x2, y2)]."""
    cross = (px - x1) * (y2 - y1) - (py - y1) * (x2 - x1)
    if abs(cross) > tol * max(1.0, math.hypot(x2 - x1, y2 - y1)):
        return False
    return (
        min(x1, x2) - tol <= px <= max(x1, x2) + tol
        and min(y1, y2) - tol <= py <= max(y1, y2) + tol
    )


def point_in_polygon(
    point: tuple[float, float],
    polygon_ground_xy: Sequence[tuple[float, float]],
) -> bool:
    """Return True if ground-plane point (x, y) is inside or on polygon_ground_xy."""
    if len(polygon_ground_xy) < 3:
        raise ValueError("polygon_ground_xy must have at least 3 vertices")

    px, py = float(point[0]), float(point[1])
    if not (math.isfinite(px) and math.isfinite(py)):
        raise ValueError("point coordinates must be finite")

    inside = False
    n = len(polygon_ground_xy)
    j = n - 1
    for i in range(n):
        xi, yi = float(polygon_ground_xy[i][0]), float(polygon_ground_xy[i][1])
        xj, yj = float(polygon_ground_xy[j][0]), float(polygon_ground_xy[j][1])
        if _point_on_segment(px, py, xi, yi, xj, yj):
            return True
        if (yi > py) != (yj > py):
            x_intersect = (xj - xi) * (py - yi) / (yj - yi) + xi
            if px < x_intersect:
                inside = not inside
        j = i
    return inside


def foot_point_from_detection(detection: Detection) -> tuple[float, float]:
    """Extract bottom-center image foot-point (u, v) from a bounding-box Detection."""
    return ((detection.x1 + detection.x2) * 0.5, detection.y2)


def _severity_for_zone(zone_type: ZoneType) -> AlertSeverity:
    """Map zone_type to alert severity."""
    if zone_type in ("danger", "water_edge"):
        return "critical"
    return "warning"


class DangerZoneMonitor:
    """Monitors calibrated ground-plane foot points and water-edge density against zones."""

    def __init__(self, zones: Sequence[DangerZoneConfig]) -> None:
        self._zones: dict[str, DangerZoneConfig] = {}
        for zone in zones:
            if zone.zone_id in self._zones:
                raise ValueError(f"Duplicate zone_id: {zone.zone_id!r}")
            self._zones[zone.zone_id] = zone

        # Continuous entry timestamps (ns) keyed by (zone_id, track_id) and zone_id (density).
        self._track_entry_ns: dict[tuple[str, int], int] = {}
        self._density_entry_ns: dict[str, int] = {}
        # Per-zone last alert timestamp (ns) for cooldown & duplicate suppression.
        self._last_alert_ns: dict[str, int] = {}

    @property
    def zones(self) -> tuple[DangerZoneConfig, ...]:
        """Return configured danger zones."""
        return tuple(self._zones.values())

    def _cooldown_elapsed(self, zone: DangerZoneConfig, timestamp_ns: int) -> bool:
        last_ns = self._last_alert_ns.get(zone.zone_id)
        if last_ns is None:
            return True
        elapsed_s = (timestamp_ns - last_ns) / 1e9
        return elapsed_s >= zone.cooldown_seconds

    def _resolve_ground_points(
        self,
        tracks: Sequence[Track],
        ground_points: Mapping[int, tuple[float, float]] | Sequence[tuple[int, tuple[float, float]]] | None,
        calibrator: HomographyCalibrator | None,
    ) -> dict[int, tuple[float, float]]:
        """Resolve track_id -> calibrated ground-plane (x_m, y_m) coordinates."""
        resolved: dict[int, tuple[float, float]] = {}
        if ground_points is not None:
            items = (
                ground_points.items()
                if isinstance(ground_points, Mapping)
                else ground_points
            )
            for track_id, xy in items:
                resolved[int(track_id)] = (float(xy[0]), float(xy[1]))

        missing_tracks = [t for t in tracks if t.track_id not in resolved]
        if missing_tracks:
            if calibrator is None or not calibrator.is_calibrated:
                raise RuntimeError(
                    "Calibrated HomographyCalibrator (or pre-projected ground_points) "
                    "is required to map Track foot points to ground coordinates"
                )
            for track in missing_tracks:
                u, v = foot_point_from_detection(track.detection)
                resolved[track.track_id] = calibrator.project_point(u, v)

        return resolved

    def update(
        self,
        timestamp_ns: int,
        tracks: Sequence[Track] = (),
        *,
        ground_points: Mapping[int, tuple[float, float]]
        | Sequence[tuple[int, tuple[float, float]]]
        | None = None,
        calibrator: HomographyCalibrator | None = None,
        zone_densities_p_m2: Mapping[str, float] | None = None,
    ) -> list[DangerZoneAlert]:
        """Evaluate all configured zones for foot-point intrusions and water-edge density."""
        track_ground_xy = self._resolve_ground_points(tracks, ground_points, calibrator)
        alerts: list[DangerZoneAlert] = []

        for zone in self._zones.values():
            zone_id = zone.zone_id
            active_tracks_in_zone: set[int] = set()

            for track_id, xy in track_ground_xy.items():
                if point_in_polygon(xy, zone.polygon_ground_xy):
                    active_tracks_in_zone.add(track_id)
                    key = (zone_id, track_id)
                    entry_ns = self._track_entry_ns.setdefault(key, timestamp_ns)
                    dwell_s = (timestamp_ns - entry_ns) / 1e9
                    if dwell_s >= zone.dwell_seconds and self._cooldown_elapsed(
                        zone, timestamp_ns
                    ):
                        density_val = (
                            float(zone_densities_p_m2[zone_id])
                            if zone_densities_p_m2 is not None
                            and zone_id in zone_densities_p_m2
                            else None
                        )
                        alerts.append(
                            DangerZoneAlert(
                                zone_id=zone_id,
                                zone_type=zone.zone_type,
                                trigger_source="foot_point_intrusion",
                                severity=_severity_for_zone(zone.zone_type),
                                track_id=track_id,
                                dwell_seconds=dwell_s,
                                density_p_m2=density_val,
                                is_simulated=zone.is_simulated,
                                timestamp_ns=timestamp_ns,
                            )
                        )
                        self._last_alert_ns[zone_id] = timestamp_ns

            # Clear dwell timers for tracks no longer continuously inside this zone.
            stale_keys = [
                k
                for k in self._track_entry_ns
                if k[0] == zone_id and k[1] not in active_tracks_in_zone
            ]
            for k in stale_keys:
                del self._track_entry_ns[k]

            # Water-edge density fallback trigger when foot-point tracking is occluded.
            if zone.zone_type == "water_edge":
                density = (
                    float(zone_densities_p_m2[zone_id])
                    if zone_densities_p_m2 is not None and zone_id in zone_densities_p_m2
                    else None
                )
                if density is not None and density >= zone.water_density_threshold:
                    entry_ns = self._density_entry_ns.setdefault(zone_id, timestamp_ns)
                    dwell_s = (timestamp_ns - entry_ns) / 1e9
                    if dwell_s >= zone.dwell_seconds and self._cooldown_elapsed(
                        zone, timestamp_ns
                    ):
                        alerts.append(
                            DangerZoneAlert(
                                zone_id=zone_id,
                                zone_type=zone.zone_type,
                                trigger_source="water_edge_density",
                                severity="critical",
                                track_id=None,
                                dwell_seconds=dwell_s,
                                density_p_m2=density,
                                is_simulated=zone.is_simulated,
                                timestamp_ns=timestamp_ns,
                            )
                        )
                        self._last_alert_ns[zone_id] = timestamp_ns
                else:
                    self._density_entry_ns.pop(zone_id, None)

        return alerts


class PhysicsCongestionDetector:
    """Physics-based congestion early warning detector (zero learned anomaly detection)."""

    def __init__(
        self,
        *,
        pressure_threshold: float = 0.5,
        conflict_threshold: float = 0.25,
        density_trend_threshold: float = 0.2,
    ) -> None:
        if not math.isfinite(pressure_threshold) or pressure_threshold < 0.0:
            raise ValueError("pressure_threshold must be a finite number >= 0")
        if not math.isfinite(conflict_threshold) or not (0.0 <= conflict_threshold <= 1.0):
            raise ValueError("conflict_threshold must be in [0.0, 1.0]")
        if not math.isfinite(density_trend_threshold) or density_trend_threshold < 0.0:
            raise ValueError("density_trend_threshold must be a finite number >= 0")

        self.pressure_threshold = pressure_threshold
        self.conflict_threshold = conflict_threshold
        self.density_trend_threshold = density_trend_threshold
        self._prev_density_by_zone: dict[str, tuple[int, float]] = {}

    def compute_indicators(
        self,
        zone_id: str,
        timestamp_ns: int,
        tracks: Sequence[Track],
        density_p_m2: float,
    ) -> PhysicsIndicators:
        """Compute deterministic speed, flow-conflict, crowd-pressure, and density-trend metrics."""
        rho = float(density_p_m2)
        if not math.isfinite(rho) or rho < 0.0:
            raise ValueError("density_p_m2 must be a finite number >= 0")

        speeds = [math.hypot(t.vx, t.vy) for t in tracks]
        if speeds:
            mean_speed = sum(speeds) / len(speeds)
            speed_variance = sum((s - mean_speed) ** 2 for s in speeds) / len(speeds)
        else:
            mean_speed = 0.0
            speed_variance = 0.0

        n = len(tracks)
        total_pairs = n * (n - 1) // 2
        if total_pairs > 0:
            opposing_pairs = 0
            for i in range(n - 1):
                ti = tracks[i]
                for j in range(i + 1, n):
                    tj = tracks[j]
                    if (ti.vx * tj.vx + ti.vy * tj.vy) < 0.0:
                        opposing_pairs += 1
            flow_conflict_ratio = opposing_pairs / total_pairs
        else:
            flow_conflict_ratio = 0.0

        crowd_pressure = rho * speed_variance

        prev = self._prev_density_by_zone.get(zone_id)
        if prev is not None and timestamp_ns > prev[0]:
            dt_s = (timestamp_ns - prev[0]) / 1e9
            density_trend = (rho - prev[1]) / dt_s
        else:
            density_trend = 0.0
        self._prev_density_by_zone[zone_id] = (timestamp_ns, rho)

        return PhysicsIndicators(
            mean_speed=mean_speed,
            speed_variance=speed_variance,
            flow_conflict_ratio=flow_conflict_ratio,
            crowd_pressure=crowd_pressure,
            density_trend=density_trend,
        )

    def update(
        self,
        zone_id: str,
        timestamp_ns: int,
        tracks: Sequence[Track],
        density_p_m2: float,
        *,
        is_simulated: bool = False,
    ) -> CongestionEarlyWarning | None:
        """Evaluate physics indicators and emit CongestionEarlyWarning when thresholds breach."""
        indicators = self.compute_indicators(zone_id, timestamp_ns, tracks, density_p_m2)

        reasons: list[str] = []
        if indicators.crowd_pressure >= self.pressure_threshold:
            reasons.append("crowd_pressure")
        if indicators.flow_conflict_ratio >= self.conflict_threshold:
            reasons.append("flow_conflict_ratio")
        if indicators.density_trend >= self.density_trend_threshold:
            reasons.append("density_trend")

        if not reasons:
            return None

        severity: AlertSeverity = (
            "critical"
            if len(reasons) >= 2
            or indicators.crowd_pressure >= 2.0 * self.pressure_threshold
            else "warning"
        )

        return CongestionEarlyWarning(
            zone_id=zone_id,
            timestamp_ns=timestamp_ns,
            is_simulated=is_simulated,
            density_p_m2=float(density_p_m2),
            mean_speed=indicators.mean_speed,
            speed_variance=indicators.speed_variance,
            flow_conflict_ratio=indicators.flow_conflict_ratio,
            crowd_pressure=indicators.crowd_pressure,
            density_trend=indicators.density_trend,
            triggered_reasons=tuple(reasons),
            severity=severity,
        )


__all__ = [
    "AlertSeverity",
    "CongestionEarlyWarning",
    "DangerZoneAlert",
    "DangerZoneConfig",
    "DangerZoneMonitor",
    "PhysicsCongestionDetector",
    "PhysicsIndicators",
    "TriggerSource",
    "ZoneType",
    "foot_point_from_detection",
    "point_in_polygon",
]
