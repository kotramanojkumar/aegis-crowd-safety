"""Zone occupancy, crowd density, dwell time, speed, and directional tripwire counting."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field


@dataclass
class ZoneConfig:
    id: str
    name: str
    zone_type: str
    polygon_norm: list[list[float]]
    area_sqm: float
    max_occupancy: int
    density_limit: float
    dwell_limit_sec: int
    is_calibrated: bool
    active: bool = True


@dataclass
class TripwireConfig:
    id: str
    name: str
    line_norm: list[list[float]]
    direction_vec: list[float]
    active: bool = True


@dataclass
class ZoneMetrics:
    zone_id: str
    name: str
    zone_type: str
    occupancy: int
    density_sqm: float | None
    avg_speed: float
    max_dwell_sec: float
    is_calibrated: bool
    risk_level: str  # normal | warning | critical
    motion_magnitude: float = 0.0
    flow_inconsistency: float = 0.0
    atzri_score: float = 0.0
    atzri_level: str = "LOW"
    atzri_trend: str = "stable"
    atzri_reasons: list[str] = field(default_factory=list)
    atzri_components: dict[str, float] = field(default_factory=dict)
    reliability: float = 1.0


@dataclass
class TripwireMetrics:
    tripwire_id: str
    name: str
    entries: int
    exits: int


@dataclass
class AlertRuleConfig:
    id: str
    zone_id: str
    rule_type: str  # overcrowding | intrusion | dwell | abnormal_motion | fall
    severity: str   # info | warning | critical
    cooldown_sec: int = 30
    muted: bool = False
    params: dict = field(default_factory=dict)


@dataclass
class AlertViolation:
    rule_id: str
    zone_id: str
    alert_type: str
    severity: str
    measured_value: float
    threshold_value: float
    explanation: str


def point_in_polygon(px: float, py: float, polygon: list[list[float]]) -> bool:
    if len(polygon) < 3:
        return False
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi = polygon[i][0], polygon[i][1]
        xj, yj = polygon[j][0], polygon[j][1]
        if ((yi > py) != (yj > py)) and (px < (xj - xi) * (py - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def _ccw(ax: float, ay: float, bx: float, by: float, cx: float, cy: float) -> float:
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def segments_intersect(
    p1: tuple[float, float],
    p2: tuple[float, float],
    q1: tuple[float, float],
    q2: tuple[float, float],
) -> bool:
    d1 = _ccw(q1[0], q1[1], q2[0], q2[1], p1[0], p1[1])
    d2 = _ccw(q1[0], q1[1], q2[0], q2[1], p2[0], p2[1])
    d3 = _ccw(p1[0], p1[1], p2[0], p2[1], q1[0], q1[1])
    d4 = _ccw(p1[0], p1[1], p2[0], p2[1], q2[0], q2[1])
    return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0))


class CrowdAnalyticsEngine:
    """Computes per-zone occupancy/density/dwell/speed and per-tripwire in/out counts."""

    def __init__(self) -> None:
        self._prev_pos: dict[int, tuple[float, float, float]] = {}  # track_id -> (x, y, ts)
        self._zone_enter_ts: dict[tuple[str, int], float] = {}  # (zone_id, track_id) -> enter_ts
        self._tripwire_counts: dict[str, list[int]] = {}  # tripwire_id -> [entries, exits]
        self._crossed_cooldown: dict[tuple[str, int], float] = {}
        self._rule_last_fired: dict[str, float] = {}

    def evaluate(
        self,
        tracks_norm: list[tuple[int, float, float]],  # (track_id, cx_norm, foot_y_norm)
        zones: list[ZoneConfig],
        tripwires: list[TripwireConfig],
        now: float | None = None,
    ) -> tuple[list[ZoneMetrics], list[TripwireMetrics]]:
        ts = now if now is not None else time.monotonic()
        speeds: dict[int, float] = {}

        # Compute instantaneous speed & tripwire crossings
        for tid, x, y in tracks_norm:
            prev = self._prev_pos.get(tid)
            if prev is not None:
                px, py, pts = prev
                dt = max(ts - pts, 1e-3)
                speeds[tid] = math.hypot(x - px, y - py) / dt
                for tw in tripwires:
                    if not tw.active or len(tw.line_norm) != 2:
                        continue
                    counts = self._tripwire_counts.setdefault(tw.id, [0, 0])
                    last_cross = self._crossed_cooldown.get((tw.id, tid), -1e9)
                    if ts - last_cross < 0.8:
                        continue
                    q1 = (tw.line_norm[0][0], tw.line_norm[0][1])
                    q2 = (tw.line_norm[1][0], tw.line_norm[1][1])
                    if segments_intersect((px, py), (x, y), q1, q2):
                        vx, vy = x - px, y - py
                        dx, dy = tw.direction_vec[0], tw.direction_vec[1]
                        dot = vx * dx + vy * dy
                        if dot >= 0:
                            counts[0] += 1  # entry
                        else:
                            counts[1] += 1  # exit
                        self._crossed_cooldown[(tw.id, tid)] = ts
            else:
                speeds[tid] = 0.0
            self._prev_pos[tid] = (x, y, ts)

        # Clean stale tracks (> 5s unseen)
        stale_tids = [tid for tid, (_, _, pts) in self._prev_pos.items() if ts - pts > 5.0]
        for tid in stale_tids:
            self._prev_pos.pop(tid, None)

        # Evaluate zones
        zone_results: list[ZoneMetrics] = []
        active_zone_tracks: set[tuple[str, int]] = set()
        for z in zones:
            if not z.active:
                continue
            inside_tids = [tid for tid, x, y in tracks_norm if point_in_polygon(x, y, z.polygon_norm)]
            occ = len(inside_tids)
            density = round(occ / z.area_sqm, 3) if (z.is_calibrated and z.area_sqm > 0) else None
            avg_spd = round(sum(speeds.get(t, 0.0) for t in inside_tids) / occ, 3) if occ > 0 else 0.0
            max_dwell = 0.0
            for tid in inside_tids:
                key = (z.id, tid)
                active_zone_tracks.add(key)
                if key not in self._zone_enter_ts:
                    self._zone_enter_ts[key] = ts
                dwell = ts - self._zone_enter_ts[key]
                if dwell > max_dwell:
                    max_dwell = dwell

            risk = "normal"
            if occ >= z.max_occupancy or (density is not None and density >= z.density_limit) or (z.zone_type == "danger" and occ > 0):
                risk = "critical"
            elif occ >= max(1, int(z.max_occupancy * 0.75)) or (density is not None and density >= z.density_limit * 0.75):
                risk = "warning"

            zone_results.append(
                ZoneMetrics(
                    zone_id=z.id,
                    name=z.name,
                    zone_type=z.zone_type,
                    occupancy=occ,
                    density_sqm=density,
                    avg_speed=avg_spd,
                    max_dwell_sec=round(max_dwell, 1),
                    is_calibrated=z.is_calibrated,
                    risk_level=risk,
                )
            )

        for key in list(self._zone_enter_ts.keys()):
            if key not in active_zone_tracks:
                self._zone_enter_ts.pop(key, None)

        tw_results: list[TripwireMetrics] = []
        for tw in tripwires:
            if not tw.active:
                continue
            counts = self._tripwire_counts.setdefault(tw.id, [0, 0])
            tw_results.append(TripwireMetrics(tripwire_id=tw.id, name=tw.name, entries=counts[0], exits=counts[1]))

        return zone_results, tw_results

    def evaluate_rules(
        self,
        zone_metrics: list[ZoneMetrics],
        zones: list[ZoneConfig],
        rules: list[AlertRuleConfig],
        now: float | None = None,
    ) -> list[AlertViolation]:
        ts = now if now is not None else time.monotonic()
        zm_map = {z.zone_id: z for z in zone_metrics}
        z_map = {z.id: z for z in zones}
        violations: list[AlertViolation] = []

        for rule in rules:
            if rule.muted:
                continue
            last_fired = self._rule_last_fired.get(rule.id, -1e9)
            if ts - last_fired < max(1, rule.cooldown_sec):
                continue

            zm = zm_map.get(rule.zone_id)
            z = z_map.get(rule.zone_id)
            if not zm or not z:
                continue

            fired: AlertViolation | None = None
            if rule.rule_type == "overcrowding":
                if zm.density_sqm is not None and zm.density_sqm >= z.density_limit:
                    fired = AlertViolation(
                        rule_id=rule.id,
                        zone_id=z.id,
                        alert_type="overcrowding",
                        severity=rule.severity,
                        measured_value=zm.density_sqm,
                        threshold_value=z.density_limit,
                        explanation=f"Zone '{z.name}' density {zm.density_sqm:.2f} p/m² exceeded limit {z.density_limit:.2f} p/m²",
                    )
                elif zm.occupancy >= z.max_occupancy:
                    fired = AlertViolation(
                        rule_id=rule.id,
                        zone_id=z.id,
                        alert_type="overcrowding",
                        severity=rule.severity,
                        measured_value=float(zm.occupancy),
                        threshold_value=float(z.max_occupancy),
                        explanation=f"Zone '{z.name}' occupancy {zm.occupancy} reached max capacity {z.max_occupancy}",
                    )
            elif rule.rule_type == "intrusion":
                if zm.occupancy > 0:
                    fired = AlertViolation(
                        rule_id=rule.id,
                        zone_id=z.id,
                        alert_type="intrusion",
                        severity=rule.severity,
                        measured_value=float(zm.occupancy),
                        threshold_value=0.0,
                        explanation=f"Intrusion detected in {z.zone_type} zone '{z.name}' ({zm.occupancy} person(s))",
                    )
            elif rule.rule_type == "dwell":
                if zm.max_dwell_sec >= z.dwell_limit_sec:
                    fired = AlertViolation(
                        rule_id=rule.id,
                        zone_id=z.id,
                        alert_type="dwell",
                        severity=rule.severity,
                        measured_value=zm.max_dwell_sec,
                        threshold_value=float(z.dwell_limit_sec),
                        explanation=f"Loitering/dwell {zm.max_dwell_sec:.0f}s in '{z.name}' exceeded {z.dwell_limit_sec}s",
                    )
            elif rule.rule_type == "abnormal_motion":
                speed_thresh = float(rule.params.get("speed_threshold", 0.35))
                if zm.avg_speed >= speed_thresh and zm.occupancy > 0:
                    fired = AlertViolation(
                        rule_id=rule.id,
                        zone_id=z.id,
                        alert_type="abnormal_motion",
                        severity=rule.severity,
                        measured_value=zm.avg_speed,
                        threshold_value=speed_thresh,
                        explanation=f"Sudden rapid movement ({zm.avg_speed:.2f}/s) detected in '{z.name}'",
                    )

            if fired is not None:
                self._rule_last_fired[rule.id] = ts
                violations.append(fired)

        return violations
