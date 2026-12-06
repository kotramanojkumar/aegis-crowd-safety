"""Phase 4.1-4.5: Advanced Crowd Density, Flow Propagation, Predictive Congestion, Anomaly Detection & Adaptive ATZRI v2."""
from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone

from .ai_orchestrator import ConfidenceEnvelope, assess_camera_quality, get_model_registry


@dataclass
class ZoneObservation:
    zone_id: str
    occupancy: int
    capacity: int
    density_sqm: float
    inflow: int
    outflow: int
    avg_speed: float
    counterflow_ratio: float
    stationary_accumulation: bool
    env_risk: float | None = None
    env_quality: float = 0.0
    fps: float = 15.0
    blur_score: float = 80.0
    dropped_frames: int = 0
    camera_status: str = "online"
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class AdvancedDensityEstimator:
    """Module 4.1: Camera-quality-aware zone density, uncertainty bounds, and 4x4 spatial heatmap."""

    MODEL_ID = "crowd-density-v2"
    MODEL_VERSION = "2.0.0"

    @staticmethod
    def estimate(
        occupancy: int,
        area_sqm: float,
        capacity: int,
        is_calibrated: bool,
        track_points_norm: list[tuple[float, float]] | None = None,
        fps: float = 15.0,
        blur_score: float = 80.0,
        dropped_frames: int = 0,
        camera_status: str = "online",
    ) -> dict:
        t0 = time.perf_counter()
        area = max(1.0, float(area_sqm or 25.0))
        cap = max(1, int(capacity or 50))
        density = round(occupancy / area, 3) if is_calibrated else None
        cam_label, cam_q = assess_camera_quality(fps, blur_score, dropped_frames, camera_status)

        # Uncertainty increases when uncalibrated, low camera quality, or dense crowd occlusion (>3.5 p/m2)
        occlusion_penalty = 0.2 if (density is not None and density > 3.5) else 0.0
        cal_penalty = 0.25 if not is_calibrated else 0.0
        conf = round(max(0.1, min(0.98, cam_q - occlusion_penalty - cal_penalty)), 3)
        uncertainty_count = round(max(0.5, occupancy * (1.0 - conf) * 0.6), 1)

        # 4x4 spatial grid heatmap from anonymous normalized centroids (no frames stored)
        grid = [[0.0 for _ in range(4)] for _ in range(4)]
        if track_points_norm:
            for nx, ny in track_points_norm:
                gx = min(3, max(0, int(nx * 4)))
                gy = min(3, max(0, int(ny * 4)))
                grid[gy][gx] += 1.0
            peak = max((max(row) for row in grid), default=1.0) or 1.0
            grid = [[round(cell / peak, 2) for cell in row] for row in grid]

        get_model_registry().record(self_id := AdvancedDensityEstimator.MODEL_ID, (time.perf_counter() - t0) * 1000.0)
        return {
            "occupancy": occupancy,
            "occupancy_uncertainty_plus_minus": uncertainty_count,
            "density_sqm": density,
            "capacity_utilization": round(occupancy / cap, 3),
            "heatmap_4x4": grid,
            "envelope": ConfidenceEnvelope(
                output_value=density if density is not None else float(occupancy),
                confidence=conf,
                uncertainty=round(1.0 - conf, 3),
                model_id=self_id,
                model_version=AdvancedDensityEstimator.MODEL_VERSION,
                timestamp=datetime.now(timezone.utc).isoformat(),
                input_freshness="live" if camera_status != "offline" else "stale",
                camera_quality=cam_label,
                contributing_factors=[
                    f"calibrated={is_calibrated}",
                    f"cam_quality={cam_label}",
                    f"occ_ratio={round(occupancy / cap, 2)}",
                ],
                unavailable_reason="" if is_calibrated else "Zone area not calibrated",
            ).to_dict(),
        }


class PredictiveCongestionEngine:
    """Module 4.3: Multi-signal congestion forecasting for 1, 3, and 5 minute horizons."""

    MODEL_ID = "congestion-predictor-v2"
    MODEL_VERSION = "2.0.0"

    def __init__(self, history_len: int = 30) -> None:
        self._history: dict[str, deque[ZoneObservation]] = {}
        self.history_len = history_len

    def push_and_predict(self, obs: ZoneObservation, horizons_min: tuple[int, ...] = (1, 3, 5)) -> dict:
        t0 = time.perf_counter()
        hist = self._history.setdefault(obs.zone_id, deque(maxlen=self.history_len))
        hist.append(obs)
        n = len(hist)
        cam_label, cam_q = assess_camera_quality(obs.fps, obs.blur_score, obs.dropped_frames, obs.camera_status)

        ys = [float(o.occupancy) for o in hist]
        cap = max(1, obs.capacity)
        # Exponentially smoothed slope + residual std error for confidence interval
        if n >= 2:
            xs = list(range(n))
            mx = sum(xs) / n
            my = sum(ys) / n
            denom = sum((x - mx) ** 2 for x in xs) or 1.0
            slope_per_step = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom
            intercept = my - slope_per_step * mx
            residuals = [y - (slope_per_step * x + intercept) for x, y in zip(xs, ys)]
            rmse = math.sqrt(sum(r * r for r in residuals) / max(1, n - 2)) if n >= 3 else 1.5
        else:
            slope_per_step = 0.0
            rmse = 0.0

        net_flow = obs.inflow - obs.outflow
        flow_pressure = max(-2.0, min(2.0, net_flow * 0.25))
        sufficient = n >= 5
        freshness = "live" if obs.camera_status != "offline" else "stale"

        forecasts = []
        for h in horizons_min:
            # Assume ~12 intervals per minute or scaled steps when running live
            step_mult = h * 1.5
            raw_pred = obs.occupancy + (slope_per_step * step_mult) + (flow_pressure * (h * 0.5))
            pred_occ = max(0, int(round(raw_pred)))
            util_pred = pred_occ / cap
            # Residual-RMSE heuristic spread (not a statistically calibrated 95% CI)
            margin = round(1.96 * rmse * math.sqrt(1.0 + 0.15 * h), 1) if sufficient else None
            band = [max(0, int(round(raw_pred - margin))), int(round(raw_pred + margin))] if margin is not None else None

            # Multi-signal congestion probability (heuristic score bounded in [0, 1])
            c_prob = (
                0.45 * min(1.0, util_pred)
                + 0.20 * min(1.0, obs.counterflow_ratio * 2.0)
                + 0.15 * (1.0 if obs.stationary_accumulation else 0.0)
                + 0.10 * (1.0 if net_flow > 0 else 0.0)
                + 0.10 * (obs.env_risk if obs.env_risk is not None else 0.0)
            )
            c_prob = round(max(0.0, min(1.0, c_prob)), 3)

            # Confidence decays with longer horizon and insufficient history
            hist_factor = min(1.0, n / 10.0)
            horizon_decay = max(0.55, 1.0 - 0.07 * h)
            conf = round(max(0.15, min(0.95, cam_q * hist_factor * horizon_decay)), 3)

            forecasts.append(
                {
                    "horizon_min": h,
                    "predicted_occupancy": pred_occ if sufficient else None,
                    "predicted_utilization": round(util_pred, 3) if sufficient else None,
                    "heuristic_uncertainty_band": band,
                    "uncertainty_basis": "residual_rmse_heuristic",
                    "congestion_probability": c_prob if sufficient else 0.0,
                    "confidence": conf,
                    "validated_history": sufficient,
                }
            )

        primary = forecasts[-1]
        reasons = [
            f"util={round(obs.occupancy / cap, 2)}",
            f"slope={round(slope_per_step, 2)}/step",
            f"net_flow={net_flow}",
        ]
        if obs.counterflow_ratio > 0.25:
            reasons.append(f"counterflow={round(obs.counterflow_ratio, 2)}")
        if obs.stationary_accumulation:
            reasons.append("stationary_accumulation")
        if not sufficient:
            reasons.append("short_history_low_confidence")

        get_model_registry().record(self.MODEL_ID, (time.perf_counter() - t0) * 1000.0)
        return {
            "zone_id": obs.zone_id,
            "status": "ready" if sufficient else "insufficient_data",
            "samples_used": n,
            "min_samples_required": 5,
            "last_updated": obs.timestamp,
            "limitations": "Short-horizon linear trend + net-flow heuristic; requires >=5 observations, assumes steady camera view, and reports a residual-RMSE heuristic uncertainty band (not a calibrated 95% CI).",
            "current_occupancy": obs.occupancy,
            "horizons": forecasts,
            "envelope": ConfidenceEnvelope(
                output_value=primary["congestion_probability"],
                confidence=primary["confidence"],
                uncertainty=round(1.0 - primary["confidence"], 3),
                model_id=self.MODEL_ID,
                model_version=self.MODEL_VERSION,
                timestamp=obs.timestamp,
                input_freshness=freshness,
                camera_quality=cam_label,
                contributing_factors=reasons,
                unavailable_reason="" if sufficient else "Insufficient historical intervals (<5); treat as early estimate",
            ).to_dict(),
        }


class CrowdAnomalyDetector:
    """Module 4.4: Aggregate statistical crowd anomaly detection (no individual profiling)."""

    MODEL_ID = "crowd-anomaly-v1"
    MODEL_VERSION = "1.0.0"

    def __init__(self, window: int = 25) -> None:
        self._occ_hist: dict[str, deque[float]] = {}
        self._flow_hist: dict[str, deque[float]] = {}
        self.window = window

    def evaluate(self, obs: ZoneObservation) -> dict:
        t0 = time.perf_counter()
        occ_q = self._occ_hist.setdefault(obs.zone_id, deque(maxlen=self.window))
        flow_q = self._flow_hist.setdefault(obs.zone_id, deque(maxlen=self.window))

        cam_label, cam_q = assess_camera_quality(obs.fps, obs.blur_score, obs.dropped_frames, obs.camera_status)
        occ_vals = list(occ_q)
        flow_vals = list(flow_q)

        occ_q.append(float(obs.occupancy))
        flow_q.append(float(obs.counterflow_ratio))

        if len(occ_vals) < 6:
            get_model_registry().record(self.MODEL_ID, (time.perf_counter() - t0) * 1000.0)
            return {
                "zone_id": obs.zone_id,
                "anomaly_detected": False,
                "anomaly_score": 0.0,
                "anomaly_type": "none",
                "requires_operator_verification": True,
                "envelope": ConfidenceEnvelope(
                    output_value=0.0,
                    confidence=round(0.3 * cam_q, 3),
                    uncertainty=round(1.0 - 0.3 * cam_q, 3),
                    model_id=self.MODEL_ID,
                    model_version=self.MODEL_VERSION,
                    timestamp=obs.timestamp,
                    input_freshness="live",
                    camera_quality=cam_label,
                    contributing_factors=["baseline_warmup"],
                    unavailable_reason="Warming up baseline distribution (<6 samples)",
                ).to_dict(),
            }

        mean_o = sum(occ_vals) / len(occ_vals)
        std_o = math.sqrt(sum((x - mean_o) ** 2 for x in occ_vals) / len(occ_vals)) or 1.0
        z_occ = abs(obs.occupancy - mean_o) / max(std_o, 1.5)

        mean_f = sum(flow_vals) / len(flow_vals)
        std_f = math.sqrt(sum((x - mean_f) ** 2 for x in flow_vals) / len(flow_vals)) or 0.1
        z_flow = max(0.0, (obs.counterflow_ratio - mean_f) / max(std_f, 0.08))

        raw_score = min(1.0, 0.5 * min(1.0, z_occ / 3.5) + 0.35 * min(1.0, z_flow / 3.0) + (0.15 if obs.stationary_accumulation else 0.0))
        anomaly_type = "none"
        factors = []
        if z_occ >= 2.5:
            anomaly_type = "sudden_density_shift"
            factors.append(f"density_z={round(z_occ, 2)}")
        if z_flow >= 2.5:
            anomaly_type = "unexpected_flow_reversal" if anomaly_type == "none" else "multi_signal_crowd_anomaly"
            factors.append(f"counterflow_z={round(z_flow, 2)}")
        if obs.stationary_accumulation:
            if anomaly_type == "none":
                anomaly_type = "stationary_accumulation"
            factors.append("stationary_accumulation")

        detected = raw_score >= 0.62 and cam_q >= 0.5
        conf = round(max(0.2, min(0.95, cam_q * (0.65 + 0.3 * min(1.0, len(occ_vals) / 20.0)))), 3)

        get_model_registry().record(self.MODEL_ID, (time.perf_counter() - t0) * 1000.0)
        return {
            "zone_id": obs.zone_id,
            "anomaly_detected": detected,
            "anomaly_score": round(raw_score, 3),
            "anomaly_type": anomaly_type,
            "requires_operator_verification": True,
            "envelope": ConfidenceEnvelope(
                output_value=round(raw_score, 3),
                confidence=conf,
                uncertainty=round(1.0 - conf, 3),
                model_id=self.MODEL_ID,
                model_version=self.MODEL_VERSION,
                timestamp=obs.timestamp,
                input_freshness="live" if obs.camera_status != "offline" else "stale",
                camera_quality=cam_label,
                contributing_factors=factors or ["within_normal_variance"],
            ).to_dict(),
        }


def compute_adaptive_atzri_v2(
    base_atzri_score: float,
    base_components: dict[str, float],
    anomaly_score: float,
    congestion_prob: float,
    cam_quality_label: str,
    cam_quality_factor: float,
    env_status: str,
) -> dict:
    """Module 4.5: Versioned Adaptive ATZRI v2.0 fusing baseline ATZRI + predictive congestion + anomaly without double-counting."""
    t0 = time.perf_counter()
    # Bounded additive boost from predictive congestion & verified anomaly signals (capped at +15 pts)
    predictive_boost = min(8.0, round(congestion_prob * 8.0, 2))
    anomaly_boost = min(7.0, round(anomaly_score * 7.0, 2)) if anomaly_score >= 0.5 else 0.0
    v2_score = round(min(100.0, base_atzri_score + predictive_boost + anomaly_boost), 1)
    level = "CRITICAL" if v2_score >= 80 else ("HIGH" if v2_score >= 60 else ("MODERATE" if v2_score >= 35 else "LOW"))

    env_penalty = 0.0 if env_status == "fresh" else (0.15 if env_status == "stale" else 0.1)
    conf = round(max(0.15, min(0.97, cam_quality_factor - env_penalty)), 3)

    get_model_registry().record("atzri-adaptive-v2", (time.perf_counter() - t0) * 1000.0)
    return {
        "atzri_version": "2.0-adaptive",
        "score": v2_score,
        "level": level,
        "base_atzri_score": round(base_atzri_score, 1),
        "predictive_boost": predictive_boost,
        "anomaly_boost": anomaly_boost,
        "components": base_components,
        "confidence": conf,
        "uncertainty": round(1.0 - conf, 3),
        "camera_quality": cam_quality_label,
        "env_status": env_status,
    }


def evaluate_early_warnings(z_live: dict, pred_info: dict) -> list[dict]:
    """Generate explainable, debounced early-warning signals from live zone telemetry and forecasts."""
    warnings: list[dict] = []
    if float(z_live.get("occupancy_growth_rate", 0.0) or 0.0) >= 0.3:
        warnings.append({"type": "rapid_occupancy_growth", "detail": f"Growth {z_live.get('occupancy_growth_rate')}/s"})
    if str(z_live.get("density_trend", "stable")) == "rising" and float(z_live.get("capacity_utilization", 0.0) or 0.0) >= 0.7:
        warnings.append({"type": "increasing_density", "detail": f"Utilization {round(float(z_live.get('capacity_utilization', 0)) * 100)}%"})
    if bool(z_live.get("flow_collapse_detected", False)):
        warnings.append({"type": "flow_deterioration", "detail": "Average crowd speed dropped sharply"})
    if bool(z_live.get("counterflow_detected", False)):
        warnings.append({"type": "counterflow_escalation", "detail": f"Counterflow ratio {z_live.get('counterflow_ratio', 0)}"})
    if bool(z_live.get("bottleneck_detected", False)):
        warnings.append({"type": "bottleneck_development", "detail": "High occupancy with net inflow and low speed"})
    if float(z_live.get("env_contribution", 0.0) or 0.0) >= 8.0 and z_live.get("env_status") == "fresh":
        warnings.append({"type": "environmental_risk_escalation", "detail": f"Env contribution +{z_live.get('env_contribution')}"})
    if pred_info.get("status") == "ready":
        h1 = (pred_info.get("horizons") or [{}])[0]
        if float(h1.get("congestion_probability", 0.0) or 0.0) >= 0.75:
            warnings.append({"type": "forecast_threshold_crossing", "detail": f"1m congestion prob {h1.get('congestion_probability')}"})
    return warnings
