"""Zone occupancy, crowd density, dwell time, speed, and directional tripwire counting."""
from __future__ import annotations

import math
import time
from collections import deque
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
class FlowConfig:
    """Configurable thresholds and persistence for per-zone crowd flow intelligence."""
    ema_alpha: float = 0.35
    persistence_frames: int = 3
    congestion_occ_ratio: float = 0.75
    stagnation_speed_thresh: float = 0.03
    counterflow_threshold: float = 0.30
    min_stationary_count: int = 3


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
    dominant_flow_deg: float = 0.0
    flow_coherence: float = 1.0
    counterflow_ratio: float = 0.0
    counterflow_detected: bool = False
    zone_entries: int = 0
    zone_exits: int = 0
    net_flow: int = 0
    persistent_congestion: bool = False
    bottleneck_detected: bool = False
    stationary_accumulation: bool = False
    flow_confidence: float = 1.0
    capacity_utilization: float = 0.0
    occupancy_growth_rate: float = 0.0
    density_trend: str = "stable"
    crowd_surge_detected: bool = False
    flow_collapse_detected: bool = False
    atzri_score: float = 0.0
    atzri_level: str = "LOW"
    atzri_trend: str = "stable"
    atzri_reasons: list[str] = field(default_factory=list)
    atzri_components: dict[str, float] = field(default_factory=dict)
    camera_score: float = 0.0
    env_contribution: float = 0.0
    env_status: str = "missing"
    env_quality: float = 0.0
    env_source: str = "open-meteo"
    env_timestamp: str | None = None
    reliability: float = 1.0


@dataclass
class TripwireMetrics:
    tripwire_id: str
    name: str
    entries: int
    exits: int
    imbalance: int = 0
    congestion_flag: bool = False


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
    """Computes per-zone occupancy/density/dwell/speed/flow and per-tripwire in/out counts."""

    def __init__(self, flow_config: FlowConfig | None = None) -> None:
        self.flow_config = flow_config or FlowConfig()
        self._prev_pos: dict[int, tuple[float, float, float]] = {}  # track_id -> (x, y, ts)
        self._zone_enter_ts: dict[tuple[str, int], float] = {}  # (zone_id, track_id) -> enter_ts
        self._zone_prev_members: dict[str, set[int]] = {}
        self._zone_inout_counts: dict[str, list[int]] = {}  # zone_id -> [entries, exits]
        self._zone_ema_speed: dict[str, float] = {}
        self._zone_ema_counterflow: dict[str, float] = {}
        self._zone_persist: dict[str, dict[str, int]] = {}  # zone_id -> {congestion, bottleneck, stationary, counterflow}
        self._zone_occ_hist: dict[str, deque[tuple[float, int]]] = {}
        self._zone_peak_speed: dict[str, float] = {}
        self._zone_last_seen: dict[tuple[str, int], float] = {}
        self._tripwire_counts: dict[str, list[int]] = {}  # tripwire_id -> [entries, exits]
        self._crossed_cooldown: dict[tuple[str, int], float] = {}
        self._rule_last_fired: dict[str, float] = {}

    def evaluate(
        self,
        tracks_norm: list[tuple[int, float, float]],  # (track_id, cx_norm, foot_y_norm)
        zones: list[ZoneConfig],
        tripwires: list[TripwireConfig],
        now: float | None = None,
        reliability: float = 1.0,
    ) -> tuple[list[ZoneMetrics], list[TripwireMetrics]]:
        ts = now if now is not None else time.monotonic()
        speeds: dict[int, float] = {}
        velocities: dict[int, tuple[float, float]] = {}

        # Compute instantaneous velocity/speed & tripwire crossings
        for tid, x, y in tracks_norm:
            prev = self._prev_pos.get(tid)
            if prev is not None:
                px, py, pts = prev
                dt = max(ts - pts, 1e-3)
                vx, vy = (x - px) / dt, (y - py) / dt
                velocities[tid] = (vx, vy)
                speeds[tid] = math.hypot(vx, vy)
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
                        mvx, mvy = x - px, y - py
                        dx, dy = tw.direction_vec[0], tw.direction_vec[1]
                        dot = mvx * dx + mvy * dy
                        if dot >= 0:
                            counts[0] += 1  # entry
                        else:
                            counts[1] += 1  # exit
                        self._crossed_cooldown[(tw.id, tid)] = ts
            else:
                velocities[tid] = (0.0, 0.0)
                speeds[tid] = 0.0
            self._prev_pos[tid] = (x, y, ts)

        # Clean stale tracks (> 5s unseen)
        stale_tids = [tid for tid, (_, _, pts) in self._prev_pos.items() if ts - pts > 5.0]
        for tid in stale_tids:
            self._prev_pos.pop(tid, None)

        # Evaluate zones independently
        cfg = self.flow_config
        zone_results: list[ZoneMetrics] = []
        active_zone_tracks: set[tuple[str, int]] = set()
        for z in zones:
            if not z.active:
                continue
            inside_tids = [tid for tid, x, y in tracks_norm if point_in_polygon(x, y, z.polygon_norm)]
            inside_set = set(inside_tids)
            prev_set = self._zone_prev_members.get(z.id, set())
            entered = len(inside_set - prev_set)
            exited = len(prev_set - inside_set)
            self._zone_prev_members[z.id] = inside_set
            zio = self._zone_inout_counts.setdefault(z.id, [0, 0])
            zio[0] += entered
            zio[1] += exited

            occ = len(inside_tids)
            density = round(occ / z.area_sqm, 3) if (z.is_calibrated and z.area_sqm > 0) else None
            raw_avg_spd = sum(speeds.get(t, 0.0) for t in inside_tids) / occ if occ > 0 else 0.0

            # EMA-smoothed speed per zone
            prev_ema_spd = self._zone_ema_speed.get(z.id, raw_avg_spd)
            ema_spd = (1.0 - cfg.ema_alpha) * prev_ema_spd + cfg.ema_alpha * raw_avg_spd
            self._zone_ema_speed[z.id] = ema_spd
            avg_spd = round(ema_spd, 4)

            # Directional flow & counterflow computed strictly from tracks inside this zone
            moving_vecs = [velocities[t] for t in inside_tids if speeds.get(t, 0.0) > 0.005]
            if moving_vecs:
                sum_ux = sum(vx / math.hypot(vx, vy) for vx, vy in moving_vecs)
                sum_uy = sum(vy / math.hypot(vx, vy) for vx, vy in moving_vecs)
                n_mov = len(moving_vecs)
                mean_ux, mean_uy = sum_ux / n_mov, sum_uy / n_mov
                coherence = min(1.0, math.hypot(mean_ux, mean_uy))
                dom_deg = round(math.degrees(math.atan2(mean_uy, mean_ux)), 1)
                if coherence > 1e-3:
                    dom_nx, dom_ny = mean_ux / coherence, mean_uy / coherence
                    opposing = sum(
                        1
                        for vx, vy in moving_vecs
                        if ((vx / math.hypot(vx, vy)) * dom_nx + (vy / math.hypot(vx, vy)) * dom_ny) < -0.25
                    )
                    raw_cf = opposing / n_mov
                else:
                    raw_cf = 0.5
            else:
                coherence = 1.0
                dom_deg = 0.0
                raw_cf = 0.0

            prev_cf = self._zone_ema_counterflow.get(z.id, raw_cf)
            ema_cf = (1.0 - cfg.ema_alpha) * prev_cf + cfg.ema_alpha * raw_cf
            self._zone_ema_counterflow[z.id] = ema_cf

            # Occupancy growth rate, density trend, surge & flow-collapse detection
            occ_hist = self._zone_occ_hist.setdefault(z.id, deque(maxlen=30))
            occ_hist.append((ts, occ))
            growth_rate = 0.0
            density_trend = "stable"
            surge_detected = False
            if len(occ_hist) >= 3:
                dt_hist = max(0.5, occ_hist[-1][0] - occ_hist[0][0])
                delta_occ = occ_hist[-1][1] - occ_hist[0][1]
                growth_rate = round(delta_occ / dt_hist, 3)
                if growth_rate >= 0.15:
                    density_trend = "rising"
                elif growth_rate <= -0.15:
                    density_trend = "falling"
                if delta_occ >= max(3, int(0.25 * max(1, z.max_occupancy))) and growth_rate >= 0.4:
                    surge_detected = True

            peak_spd = self._zone_peak_speed.get(z.id, ema_spd)
            if ema_spd > peak_spd:
                peak_spd = ema_spd
            else:
                peak_spd = 0.98 * peak_spd + 0.02 * ema_spd
            self._zone_peak_speed[z.id] = peak_spd
            flow_collapse = bool(occ >= 3 and peak_spd >= 0.08 and ema_spd <= 0.4 * peak_spd)
            cap_util = round(min(2.0, occ / max(1, z.max_occupancy)), 3)

            # Persistence counters (prevent single-frame noise alerts)
            p_state = self._zone_persist.setdefault(
                z.id, {"congestion": 0, "bottleneck": 0, "stationary": 0, "counterflow": 0}
            )
            occ_ratio = occ / max(1, z.max_occupancy)
            is_high_occ = occ_ratio >= cfg.congestion_occ_ratio
            is_slow = ema_spd <= cfg.stagnation_speed_thresh
            p_state["congestion"] = (p_state["congestion"] + 1) if (is_high_occ and is_slow) else 0
            p_state["bottleneck"] = (p_state["bottleneck"] + 1) if (occ_ratio >= 0.70 and is_slow and zio[0] > zio[1]) else 0
            p_state["stationary"] = (p_state["stationary"] + 1) if (occ >= cfg.min_stationary_count and is_slow) else 0
            p_state["counterflow"] = (p_state["counterflow"] + 1) if (ema_cf >= cfg.counterflow_threshold and len(moving_vecs) >= 2) else 0

            # Flow measurement confidence accounts for calibration, sample size, and stream reliability
            sample_factor = min(1.0, occ / 3.0) if occ > 0 else 0.4
            calib_factor = 1.0 if z.is_calibrated else 0.75
            flow_conf = round(max(0.0, min(1.0, reliability * sample_factor * calib_factor)), 2)

            max_dwell = 0.0
            for tid in inside_tids:
                key = (z.id, tid)
                active_zone_tracks.add(key)
                self._zone_last_seen[key] = ts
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
                    dominant_flow_deg=dom_deg,
                    flow_coherence=round(coherence, 3),
                    counterflow_ratio=round(ema_cf, 3),
                    counterflow_detected=p_state["counterflow"] >= cfg.persistence_frames,
                    zone_entries=zio[0],
                    zone_exits=zio[1],
                    net_flow=zio[0] - zio[1],
                    persistent_congestion=p_state["congestion"] >= cfg.persistence_frames,
                    bottleneck_detected=p_state["bottleneck"] >= cfg.persistence_frames,
                    stationary_accumulation=p_state["stationary"] >= cfg.persistence_frames,
                    flow_confidence=flow_conf,
                    capacity_utilization=cap_util,
                    occupancy_growth_rate=growth_rate,
                    density_trend=density_trend,
                    crowd_surge_detected=surge_detected,
                    flow_collapse_detected=flow_collapse,
                )
            )

        for key in list(self._zone_enter_ts.keys()):
            if key not in active_zone_tracks and (ts - self._zone_last_seen.get(key, 0.0)) > 1.5:
                self._zone_enter_ts.pop(key, None)
                self._zone_last_seen.pop(key, None)

        for ck in list(self._crossed_cooldown.keys()):
            if (ts - self._crossed_cooldown[ck]) > 5.0:
                self._crossed_cooldown.pop(ck, None)

        tw_results: list[TripwireMetrics] = []
        for tw in tripwires:
            if not tw.active:
                continue
            counts = self._tripwire_counts.setdefault(tw.id, [0, 0])
            imbalance = counts[0] - counts[1]
            tw_results.append(
                TripwireMetrics(
                    tripwire_id=tw.id,
                    name=tw.name,
                    entries=counts[0],
                    exits=counts[1],
                    imbalance=imbalance,
                    congestion_flag=abs(imbalance) >= 10,
                )
            )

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


def detect_scene_events(zone_metrics: list[ZoneMetrics], camera_id: str = "") -> list[dict]:
    """Produce explainable, privacy-preserving scene-level events with heuristic evidence scores."""
    from datetime import datetime, timezone

    now_iso = datetime.now(timezone.utc).isoformat()
    events: list[dict] = []
    for zm in zone_metrics:
        base_conf = round(max(0.1, min(1.0, float(zm.flow_confidence or 0.7))), 2)
        if zm.crowd_surge_detected:
            events.append(
                {
                    "event_type": "crowd_surge",
                    "camera_id": camera_id,
                    "zone_id": zm.zone_id,
                    "zone_name": zm.name,
                    "timestamp": now_iso,
                    "severity": "high",
                    "confidence_type": "heuristic_evidence_score",
                    "evidence_score": base_conf,
                    "supporting_signals": [f"occupancy={zm.occupancy}", f"growth_rate={zm.occupancy_growth_rate}/s"],
                    "thresholds_crossed": ["occupancy_growth_rate >= 0.4/s"],
                    "recommended_action": f"Monitor entry flow into '{zm.name}' and prepare crowd marshals.",
                }
            )
        if zm.flow_collapse_detected:
            events.append(
                {
                    "event_type": "flow_collapse",
                    "camera_id": camera_id,
                    "zone_id": zm.zone_id,
                    "zone_name": zm.name,
                    "timestamp": now_iso,
                    "severity": "high",
                    "confidence_type": "heuristic_evidence_score",
                    "evidence_score": base_conf,
                    "supporting_signals": [f"occupancy={zm.occupancy}", f"avg_speed={zm.avg_speed:.3f}"],
                    "thresholds_crossed": ["avg_speed <= 40% of recent peak"],
                    "recommended_action": f"Inspect '{zm.name}' for downstream blockage or stalled exit.",
                }
            )
        if zm.counterflow_detected:
            events.append(
                {
                    "event_type": "counterflow_escalation",
                    "camera_id": camera_id,
                    "zone_id": zm.zone_id,
                    "zone_name": zm.name,
                    "timestamp": now_iso,
                    "severity": "warning",
                    "confidence_type": "heuristic_evidence_score",
                    "evidence_score": round(min(1.0, base_conf * (0.6 + 0.4 * zm.counterflow_ratio)), 2),
                    "supporting_signals": [f"counterflow_ratio={zm.counterflow_ratio:.2f}", f"occupancy={zm.occupancy}"],
                    "thresholds_crossed": ["counterflow_ratio >= 0.30 for >= 3 frames"],
                    "recommended_action": f"Establish directional lane separation in '{zm.name}'.",
                }
            )
        if zm.bottleneck_detected:
            events.append(
                {
                    "event_type": "bottleneck_buildup",
                    "camera_id": camera_id,
                    "zone_id": zm.zone_id,
                    "zone_name": zm.name,
                    "timestamp": now_iso,
                    "severity": "high",
                    "confidence_type": "heuristic_evidence_score",
                    "evidence_score": base_conf,
                    "supporting_signals": [f"capacity_util={zm.capacity_utilization:.2f}", f"net_flow={zm.net_flow}", f"avg_speed={zm.avg_speed:.3f}"],
                    "thresholds_crossed": ["capacity_utilization >= 0.70", "net_flow > 0", "stagnant_speed"],
                    "recommended_action": f"Open alternate egress or meter inflow to '{zm.name}'.",
                }
            )
        if zm.stationary_accumulation:
            events.append(
                {
                    "event_type": "stationary_accumulation",
                    "camera_id": camera_id,
                    "zone_id": zm.zone_id,
                    "zone_name": zm.name,
                    "timestamp": now_iso,
                    "severity": "warning",
                    "confidence_type": "heuristic_evidence_score",
                    "evidence_score": base_conf,
                    "supporting_signals": [f"occupancy={zm.occupancy}", f"avg_speed={zm.avg_speed:.3f}"],
                    "thresholds_crossed": ["stationary_count >= 3 for >= 3 frames"],
                    "recommended_action": f"Verify whether '{zm.name}' is a normal queue or unexpected stoppage.",
                }
            )
        if zm.zone_type in ("restricted", "danger") and zm.occupancy > 0:
            events.append(
                {
                    "event_type": "restricted_zone_occupancy",
                    "camera_id": camera_id,
                    "zone_id": zm.zone_id,
                    "zone_name": zm.name,
                    "timestamp": now_iso,
                    "severity": "critical",
                    "confidence_type": "heuristic_evidence_score",
                    "evidence_score": base_conf,
                    "supporting_signals": [f"zone_type={zm.zone_type}", f"occupancy={zm.occupancy}"],
                    "thresholds_crossed": ["restricted_zone_occupancy > 0"],
                    "recommended_action": f"Dispatch security to clear '{zm.name}' immediately.",
                }
            )
    return events
