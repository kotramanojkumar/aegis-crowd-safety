"""ATZRI — Adaptive Temporal Zone-Risk Intelligence (research baseline)."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field


@dataclass
class ATZRIWeights:
    wD: float = 0.20  # Normalized density indicator
    wO: float = 0.18  # Normalized occupancy indicator
    wM: float = 0.15  # Movement anomaly indicator
    wF: float = 0.12  # Flow inconsistency indicator
    wZ: float = 0.18  # Zone violation indicator (restricted/danger)
    wE: float = 0.07  # Exit congestion indicator
    wP: float = 0.10  # Temporal persistence indicator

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


class ATZRIEngine:
    """Computes explainable per-zone ATZRI risk with smoothing, persistence, and hysteresis."""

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
    ) -> ATZRIAssessment:
        w = self.weights

        # Normalized indicators in [0, 1]
        O = min(1.0, occupancy / max(1, max_occupancy))
        D = min(1.0, (density_sqm / max(0.1, density_limit))) if density_sqm is not None else O
        M = max(0.0, min(1.0, motion_anomaly))
        F = max(0.0, min(1.0, flow_inconsistency))
        Z = 1.0 if (zone_type in ("restricted", "danger") and occupancy > 0) else 0.0
        E = min(1.0, O * (0.5 + 0.5 * F)) if zone_type == "entry_exit" else 0.0

        hist = self._history.setdefault(zone_id, deque(maxlen=self.window_size))
        elevated_count = sum(1 for v in hist if v >= 40.0)
        P = min(1.0, elevated_count / max(1, self.window_size // 2))

        raw_score = 100.0 * (w.wD * D + w.wO * O + w.wM * M + w.wF * F + w.wZ * Z + w.wE * E + w.wP * P)

        prev_score = self._smooth_score.get(zone_id, raw_score)
        # Do not treat missing detections (low reliability C) as zero risk automatically:
        # attenuate update rate when reliability is low.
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
        if not reasons:
            reasons.append("Normal crowd conditions")

        action = "Continue passive monitoring."
        if level == "CRITICAL":
            action = "Dispatch responder immediately, open alternate exits, and restrict inbound flow."
        elif level == "HIGH":
            action = "Alert floor supervisor, monitor exit clearance, and prepare crowd redirection."
        elif level == "MODERATE":
            action = "Watch zone trend closely and verify camera/zone clearance."

        return ATZRIAssessment(
            zone_id=zone_id,
            score=smooth,
            previous_score=round(prev_score, 1),
            level=level,
            trend=trend,
            reliability=round(reliability, 2),
            components={
                "D": round(D, 3),
                "O": round(O, 3),
                "M": round(M, 3),
                "F": round(F, 3),
                "Z": round(Z, 3),
                "E": round(E, 3),
                "P": round(P, 3),
            },
            reasons=reasons,
            recommended_action=action,
        )
