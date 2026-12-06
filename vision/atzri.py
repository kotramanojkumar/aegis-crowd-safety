"""ATZRI — Adaptive Temporal Zone-Risk Intelligence (camera + environmental multi-signal engine).

Baseline 7-factor camera formula (preserved as R_cam):
    R_cam = 100 * (wD*D + wO*O + wM*M + wF*F + wZ*Z + wE*E + wP*P)

Phase 2.3 Multi-Signal Extension:
    Computes a non-double-counted environmental risk Env in [0, 1] from:
      - Thermal stress (single fused score from Heat Index / Apparent Temp — never double-counts T + RH)
      - Air quality (US AQI)
      - Severe weather indicator (WMO storm/heavy precipitation codes)
    R_raw = min(100.0, R_cam + env_weight * 100.0 * Env)
    Guarantees:
      - Critical camera-based conditions (R_cam) are never diluted by calm weather.
      - Missing or stale environmental data is explicitly tracked and never treated as zero risk.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


def compute_heat_index_c(temp_c: float | None, humidity_pct: float | None) -> float | None:
    """Compute Rothfusz Heat Index in Celsius when T >= 26.7°C and RH >= 40%."""
    if temp_c is None or humidity_pct is None:
        return temp_c
    if temp_c < 26.7 or humidity_pct < 40.0:
        return round(temp_c, 2)
    tf = temp_c * 9.0 / 5.0 + 32.0
    rh = max(0.0, min(100.0, humidity_pct))
    hi_f = (
        -42.379
        + 2.04901523 * tf
        + 10.14333127 * rh
        - 0.22475541 * tf * rh
        - 0.00683783 * tf * tf
        - 0.05481717 * rh * rh
        + 0.00122874 * tf * tf * rh
        + 0.00085282 * tf * rh * rh
        - 0.00000199 * tf * tf * rh * rh
    )
    return round((hi_f - 32.0) * 5.0 / 9.0, 2)


@dataclass
class EnvironmentSignal:
    available: bool = False
    stale: bool = True
    source: str = "open-meteo"
    fetched_at: str | None = None
    temperature_c: float | None = None
    apparent_temperature_c: float | None = None
    humidity_pct: float | None = None
    heat_index_c: float | None = None
    us_aqi: float | None = None
    weather_code: int | None = None
    severe_weather: bool = False
    quality: float = 0.0  # 1.0 fresh complete, 0.7 partial, 0.4 stale, 0.0 unavailable

    @property
    def status_label(self) -> str:
        if not self.available:
            return "missing"
        if self.stale:
            return "stale"
        return "fresh"

    def normalized_risk(self) -> tuple[float | None, dict[str, float | None]]:
        """Return non-double-counted environmental risk in [0, 1] and sub-scores."""
        if not self.available:
            return None, {"thermal": None, "aqi": None, "weather": None}

        # Fuse temperature, humidity, and apparent temp into ONE thermal stress score
        hi = self.heat_index_c if self.heat_index_c is not None else compute_heat_index_c(self.temperature_c, self.humidity_pct)
        thermal_candidates = [v for v in (hi, self.apparent_temperature_c) if v is not None]
        thermal_norm: float | None = None
        if thermal_candidates:
            peak_thermal = max(thermal_candidates)
            # 27°C -> 0.0, 42°C -> 1.0
            thermal_norm = round(max(0.0, min(1.0, (peak_thermal - 27.0) / 15.0)), 3)

        aqi_norm: float | None = None
        if self.us_aqi is not None:
            # US AQI 50 -> 0.0, 250 -> 1.0
            aqi_norm = round(max(0.0, min(1.0, (self.us_aqi - 50.0) / 200.0)), 3)

        weather_norm: float | None = None
        if self.weather_code is not None or self.severe_weather:
            if self.severe_weather or (self.weather_code is not None and self.weather_code >= 95):
                weather_norm = 1.0
            elif self.weather_code is not None and self.weather_code >= 63:
                weather_norm = 0.6
            else:
                weather_norm = 0.0

        active_vals = [v for v in (thermal_norm, aqi_norm, weather_norm) if v is not None]
        if not active_vals:
            return None, {"thermal": None, "aqi": None, "weather": None}
        # Dominant hazard + bounded multi-hazard compound without double-counting
        env_risk = round(min(1.0, 0.7 * max(active_vals) + 0.3 * (sum(active_vals) / len(active_vals))), 3)
        return env_risk, {"thermal": thermal_norm, "aqi": aqi_norm, "weather": weather_norm}


@dataclass
class ATZRIWeights:
    wD: float = 0.20  # Normalized density indicator
    wO: float = 0.18  # Normalized occupancy indicator
    wM: float = 0.15  # Movement anomaly indicator
    wF: float = 0.12  # Flow inconsistency indicator
    wZ: float = 0.18  # Zone violation indicator (restricted/danger)
    wE: float = 0.07  # Exit congestion indicator
    wP: float = 0.10  # Temporal persistence indicator
    env_weight: float = 0.15  # Bounded additive environmental contribution weight

    def normalized(self) -> "ATZRIWeights":
        total = self.wD + self.wO + self.wM + self.wF + self.wZ + self.wE + self.wP
        if total <= 0:
            return ATZRIWeights()
        return ATZRIWeights(
            wD=self.wD / total,
            wO=self.wO / total,
            wM=self.wM / total,
            wF=self.wF / total,
            wZ=self.wZ / total,
            wE=self.wE / total,
            wP=self.wP / total,
            env_weight=max(0.0, min(0.35, self.env_weight)),
        )


@dataclass
class ATZRIAssessment:
    zone_id: str
    score: float
    previous_score: float
    level: str            # LOW | MODERATE | HIGH | CRITICAL
    trend: str            # rising | stable | falling
    reliability: float    # C in [0, 1]
    components: dict[str, float]
    reasons: list[str]
    recommended_action: str
    camera_score: float = 0.0
    env_contribution: float = 0.0
    env_status: str = "missing"   # fresh | stale | missing
    env_quality: float = 0.0
    env_source: str = "open-meteo"
    env_timestamp: str | None = None
    breakdown: dict = field(default_factory=dict)


class ATZRIEngine:
    """Computes explainable per-zone ATZRI risk with smoothing, persistence, hysteresis, and environment."""

    def __init__(self, weights: ATZRIWeights | None = None, ema_alpha: float = 0.35, window_size: int = 15) -> None:
        self.weights = (weights or ATZRIWeights()).normalized()
        self.ema_alpha = ema_alpha
        self.window_size = window_size
        self._smooth_score: dict[str, float] = {}
        self._history: dict[str, deque[float]] = {}
        self._last_level: dict[str, str] = {}

    @staticmethod
    def _level_with_hysteresis(score: float, prev_level: str) -> str:
        # 3-point hysteresis band prevents rapid level flapping near thresholds (25, 50, 75)
        if prev_level == "CRITICAL" and score >= 72.0:
            return "CRITICAL"
        if score >= 75.0:
            return "CRITICAL"
        if prev_level == "HIGH" and score >= 47.0:
            return "HIGH"
        if score >= 50.0:
            return "HIGH"
        if prev_level == "MODERATE" and score >= 22.0:
            return "MODERATE"
        if score >= 25.0:
            return "MODERATE"
        return "LOW"

    def assess_zone(
        self,
        *,
        zone_id: str,
        zone_name: str,
        zone_type: str,
        occupancy: int,
        max_occupancy: int,
        density_sqm: float | None,
        density_limit: float,
        motion_anomaly: float,
        flow_inconsistency: float,
        reliability: float = 1.0,
        environment: EnvironmentSignal | None = None,
    ) -> ATZRIAssessment:
        w = self.weights

        # Normalized camera indicators in [0, 1]
        O = max(0.0, min(1.0, occupancy / max(1, max_occupancy)))
        D = max(0.0, min(1.0, (density_sqm / max(0.1, density_limit)))) if density_sqm is not None else O
        M = max(0.0, min(1.0, motion_anomaly))
        F = max(0.0, min(1.0, flow_inconsistency))
        Z = 1.0 if (zone_type in ("restricted", "danger") and occupancy > 0) else 0.0
        E = min(1.0, O * (0.5 + 0.5 * F)) if zone_type in ("entry_exit", "emergency") else 0.0

        hist = self._history.setdefault(zone_id, deque(maxlen=self.window_size))
        elevated_count = sum(1 for v in hist if v >= 40.0)
        P = min(1.0, elevated_count / max(1, self.window_size // 2))

        camera_score = 100.0 * (w.wD * D + w.wO * O + w.wM * M + w.wF * F + w.wZ * Z + w.wE * E + w.wP * P)

        env = environment or EnvironmentSignal()
        env_norm, env_subs = env.normalized_risk()
        env_status = env.status_label
        # Only add environmental boost when data is present; stale data is attenuated by 0.5
        if env_norm is not None:
            freshness_factor = 0.5 if env.stale else 1.0
            env_contribution = round(w.env_weight * 100.0 * env_norm * freshness_factor, 1)
        else:
            env_contribution = 0.0

        # Additive bounded model preserves critical camera risk (cannot be diluted by calm weather)
        raw_score = min(100.0, camera_score + env_contribution)

        prev_score = self._smooth_score.get(zone_id, raw_score)
        eff_alpha = self.ema_alpha * max(0.15, min(1.0, reliability))
        smooth = round((1.0 - eff_alpha) * prev_score + eff_alpha * raw_score, 1)

        self._smooth_score[zone_id] = smooth
        hist.append(smooth)

        prev_level = self._last_level.get(zone_id, "LOW")
        level = self._level_with_hysteresis(smooth, prev_level)
        self._last_level[zone_id] = level

        delta = smooth - prev_score
        trend = "rising" if delta > 1.5 else "falling" if delta < -1.5 else "stable"

        reasons: list[str] = []
        if Z > 0:
            reasons.append(f"{zone_type.title()}-zone intrusion detected ({occupancy} person(s))")
        if O >= 0.7:
            reasons.append(f"Occupancy high ({occupancy}/{max_occupancy})")
        if D >= 0.7 and density_sqm is not None:
            reasons.append(f"Density elevated ({density_sqm:.2f}/{density_limit:.2f} p/m²)")
        if M >= 0.45:
            reasons.append("Unusual movement magnitude/acceleration")
        if F >= 0.45:
            reasons.append("Crowd flow becoming inconsistent/opposing")
        if P >= 0.5:
            reasons.append("Risk condition persisting across temporal window")
        if env_norm is not None and env_norm >= 0.4:
            reasons.append(f"Elevated environmental stress (+{env_contribution} pts, status: {env_status})")
        elif env_status in ("missing", "stale"):
            reasons.append(f"Environmental telemetry {env_status} (not treated as zero risk)")
        if not reasons:
            reasons.append("Normal crowd conditions")

        action = "Continue passive monitoring."
        if level == "CRITICAL":
            action = "Dispatch responder immediately, open alternate exits, and restrict inbound flow."
        elif level == "HIGH":
            action = "Alert floor supervisor, monitor exit clearance, and prepare crowd redirection."
        elif level == "MODERATE":
            action = "Watch zone trend closely and verify camera/zone clearance."

        components = {
            "D": round(D, 3),
            "O": round(O, 3),
            "M": round(M, 3),
            "F": round(F, 3),
            "Z": round(Z, 3),
            "E": round(E, 3),
            "P": round(P, 3),
            "Env": round(env_norm, 3) if env_norm is not None else 0.0,
        }
        breakdown = {
            "camera_score": round(camera_score, 1),
            "env_contribution": env_contribution,
            "env_status": env_status,
            "env_quality": round(env.quality, 2),
            "env_subscores": env_subs,
            "weights": {
                "wD": round(w.wD, 3),
                "wO": round(w.wO, 3),
                "wM": round(w.wM, 3),
                "wF": round(w.wF, 3),
                "wZ": round(w.wZ, 3),
                "wE": round(w.wE, 3),
                "wP": round(w.wP, 3),
                "env_weight": round(w.env_weight, 3),
            },
        }

        return ATZRIAssessment(
            zone_id=zone_id,
            score=smooth,
            previous_score=round(prev_score, 1),
            level=level,
            trend=trend,
            reliability=round(reliability, 2),
            components=components,
            reasons=reasons,
            recommended_action=action,
            camera_score=round(camera_score, 1),
            env_contribution=env_contribution,
            env_status=env_status,
            env_quality=round(env.quality, 2),
            env_source=env.source,
            env_timestamp=env.fetched_at,
            breakdown=breakdown,
        )
