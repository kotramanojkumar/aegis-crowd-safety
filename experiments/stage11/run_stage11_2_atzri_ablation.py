"""Stage 11.2 — Controlled 7-Configuration ATZRI Ablation Study.

Isolated research-only evaluation harness; does NOT modify production vision/atzri.py.
Config G delegates directly to the unmodified production vision.atzri.ATZRIEngine.
"""
from __future__ import annotations

import csv
import json
import os
import random
import sys
from collections import deque
from dataclasses import dataclass

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from vision.atzri import ATZRIEngine, ATZRIWeights, EnvironmentSignal


@dataclass
class StepInput:
    occupancy: int
    max_occupancy: int
    density_sqm: float | None
    density_limit: float
    motion_anomaly: float
    flow_inconsistency: float
    zone_type: str
    reliability: float
    environment: EnvironmentSignal
    gt_hazard: bool  # True if ground-truth step is a genuine HIGH/CRITICAL hazard


class AblationATZRIAdapter:
    """Research-only ablation adapter for configurations A through F."""

    def __init__(self, config_id: str) -> None:
        self.config_id = config_id
        self.weights = ATZRIWeights().normalized()
        self.ema_alpha = 0.35
        self.window_size = 15
        self._smooth_score: dict[str, float] = {}
        self._history: dict[str, deque[float]] = {}
        self._last_level: dict[str, str] = {}

    @staticmethod
    def _level_raw(score: float) -> str:
        if score >= 75.0:
            return "CRITICAL"
        if score >= 50.0:
            return "HIGH"
        if score >= 25.0:
            return "MODERATE"
        return "LOW"

    def assess_zone(self, *, zone_id: str, s: StepInput) -> tuple[float, str]:
        w = self.weights
        O = min(1.0, s.occupancy / max(1, s.max_occupancy))
        D = min(1.0, (s.density_sqm / max(0.1, s.density_limit))) if s.density_sqm is not None else O
        M = max(0.0, min(1.0, s.motion_anomaly))
        F = max(0.0, min(1.0, s.flow_inconsistency))
        Z = 1.0 if (s.zone_type in ("restricted", "danger") and s.occupancy > 0) else 0.0
        E = min(1.0, O * (0.5 + 0.5 * F)) if s.zone_type in ("entry_exit", "emergency") else 0.0

        hist = self._history.setdefault(zone_id, deque(maxlen=self.window_size))
        elevated_count = sum(1 for v in hist if v >= 40.0)
        P = min(1.0, elevated_count / max(1, self.window_size // 2))

        cid = self.config_id
        if cid == "A":
            # Occupancy-only baseline
            raw_score = 100.0 * O
            use_temporal = False
            use_env = False
            attenuate_stale = False
        elif cid == "B":
            # Occupancy + Density (renormalized over wO, wD)
            denom = w.wO + w.wD
            raw_score = 100.0 * ((w.wD * D + w.wO * O) / denom)
            use_temporal = False
            use_env = False
            attenuate_stale = False
        elif cid == "C":
            # B + Motion + Flow (renormalized over wD, wO, wM, wF)
            denom = w.wD + w.wO + w.wM + w.wF
            raw_score = 100.0 * ((w.wD * D + w.wO * O + w.wM * M + w.wF * F) / denom)
            use_temporal = False
            use_env = False
            attenuate_stale = False
        elif cid == "D":
            # C + Zone sensitivity (Z, E), no persistence/EMA/hysteresis, no env
            denom = w.wD + w.wO + w.wM + w.wF + w.wZ + w.wE
            raw_score = 100.0 * ((w.wD * D + w.wO * O + w.wM * M + w.wF * F + w.wZ * Z + w.wE * E) / denom)
            use_temporal = False
            use_env = False
            attenuate_stale = False
        elif cid == "E":
            # Full 7 camera signals + EMA + persistence + hysteresis, no env
            raw_score = 100.0 * (w.wD * D + w.wO * O + w.wM * M + w.wF * F + w.wZ * Z + w.wE * E + w.wP * P)
            use_temporal = True
            use_env = False
            attenuate_stale = False
        elif cid == "F":
            # Full 7 camera + temporal + env WITHOUT staleness attenuation
            cam = 100.0 * (w.wD * D + w.wO * O + w.wM * M + w.wF * F + w.wZ * Z + w.wE * E + w.wP * P)
            env_norm, _ = s.environment.normalized_risk()
            env_contrib = round(w.env_weight * 100.0 * env_norm, 1) if env_norm is not None else 0.0
            raw_score = min(100.0, cam + env_contrib)
            use_temporal = True
            use_env = True
            attenuate_stale = False
        else:
            raise ValueError(f"Unsupported ablation config: {cid}")

        if use_temporal:
            prev_score = self._smooth_score.get(zone_id, raw_score)
            eff_alpha = self.ema_alpha * max(0.15, min(1.0, s.reliability))
            score = round((1.0 - eff_alpha) * prev_score + eff_alpha * raw_score, 1)
            self._smooth_score[zone_id] = score
            hist.append(score)
            prev_level = self._last_level.get(zone_id, "LOW")
            level = ATZRIEngine._level_with_hysteresis(score, prev_level)
            self._last_level[zone_id] = level
        else:
            score = round(raw_score, 1)
            self._smooth_score[zone_id] = score
            hist.append(score)
            level = self._level_raw(score)
            self._last_level[zone_id] = level

        return score, level


def build_scenarios(seed: int = 42) -> dict[str, list[StepInput]]:
    rng = random.Random(seed)
    calm_env = EnvironmentSignal(available=True, stale=False, temperature_c=24.0, humidity_pct=45.0, us_aqi=45.0, severe_weather=False, quality=1.0)
    severe_env_fresh = EnvironmentSignal(available=True, stale=False, temperature_c=42.0, humidity_pct=70.0, us_aqi=220.0, severe_weather=True, quality=1.0)
    severe_env_stale = EnvironmentSignal(available=True, stale=True, temperature_c=42.0, humidity_pct=70.0, us_aqi=220.0, severe_weather=True, quality=0.4)

    scenarios: dict[str, list[StepInput]] = {}

    # S1: Normal steady low-crowd baseline (40 steps, all benign)
    scenarios["S1_normal_steady"] = [
        StepInput(
            occupancy=5 + rng.randint(0, 2), max_occupancy=20,
            density_sqm=0.7 + rng.uniform(0.0, 0.2), density_limit=3.5,
            motion_anomaly=0.10 + rng.uniform(0.0, 0.08),
            flow_inconsistency=0.12 + rng.uniform(0.0, 0.08),
            zone_type="normal", reliability=1.0, environment=calm_env, gt_hazard=False,
        )
        for _ in range(40)
    ]

    # S2: High occupancy ramp (t=0..11 benign, t=12..39 hazardous high occupancy/density)
    s2 = []
    for t in range(40):
        occ = 5 if t < 12 else min(20, 14 + (t - 12) // 3)
        dens = 0.8 if t < 12 else min(3.8, 2.7 + (t - 12) * 0.05)
        s2.append(StepInput(
            occupancy=occ, max_occupancy=20, density_sqm=dens, density_limit=3.5,
            motion_anomaly=0.18 if t < 12 else 0.55,
            flow_inconsistency=0.15 if t < 12 else 0.50,
            zone_type="normal", reliability=1.0, environment=calm_env,
            gt_hazard=(t >= 12),
        ))
    scenarios["S2_high_occupancy_ramp"] = s2

    # S3: Counterflow bottleneck at moderate occupancy in entry_exit zone (t=10..31 hazard)
    s3 = []
    for t in range(40):
        haz = 10 <= t <= 31
        s3.append(StepInput(
            occupancy=11 if haz else 6, max_occupancy=20,
            density_sqm=2.0 if haz else 0.9, density_limit=3.5,
            motion_anomaly=0.82 if haz else 0.15,
            flow_inconsistency=0.88 if haz else 0.12,
            zone_type="entry_exit", reliability=1.0, environment=calm_env,
            gt_hazard=haz,
        ))
    scenarios["S3_counterflow_bottleneck"] = s3

    # S4: Restricted zone intrusion with moderate-high agitation (t=10..29 hazard)
    s4 = []
    for t in range(40):
        haz = 10 <= t <= 29
        s4.append(StepInput(
            occupancy=6 if haz else 0, max_occupancy=20,
            density_sqm=1.1 if haz else 0.0, density_limit=3.5,
            motion_anomaly=0.72 if haz else 0.05,
            flow_inconsistency=0.65 if haz else 0.05,
            zone_type="restricted", reliability=1.0, environment=calm_env,
            gt_hazard=haz,
        ))
    scenarios["S4_restricted_intrusion"] = s4

    # S5: Panic motion surge at moderate occupancy (t=12..31 hazard)
    s5 = []
    for t in range(40):
        haz = 12 <= t <= 31
        s5.append(StepInput(
            occupancy=10 if haz else 6, max_occupancy=20,
            density_sqm=1.9 if haz else 0.9, density_limit=3.5,
            motion_anomaly=0.92 if haz else 0.15,
            flow_inconsistency=0.88 if haz else 0.15,
            zone_type="normal", reliability=1.0, environment=calm_env,
            gt_hazard=haz,
        ))
    scenarios["S5_panic_motion_surge"] = s5

    # S6: Transient 2-frame detector noise spike (all benign)
    s6 = []
    for t in range(40):
        spike = t in (15, 16)
        s6.append(StepInput(
            occupancy=16 if spike else 6, max_occupancy=20,
            density_sqm=2.6 if spike else 0.9, density_limit=3.5,
            motion_anomaly=0.40 if spike else 0.12,
            flow_inconsistency=0.35 if spike else 0.12,
            zone_type="normal", reliability=0.45 if spike else 1.0,
            environment=calm_env, gt_hazard=False,
        ))
    scenarios["S6_transient_noise_spike"] = s6

    # S7: Boundary oscillation around HIGH threshold (all benign elevated-moderate)
    s7 = []
    for t in range(40):
        osc = (t % 2 == 0)
        s7.append(StepInput(
            occupancy=10 if osc else 9, max_occupancy=20,
            density_sqm=1.78 if osc else 1.65, density_limit=3.5,
            motion_anomaly=0.48 if osc else 0.42,
            flow_inconsistency=0.48 if osc else 0.40,
            zone_type="normal", reliability=1.0, environment=calm_env, gt_hazard=False,
        ))
    scenarios["S7_boundary_oscillation"] = s7

    # S8: Moderate-high crowd + fresh severe weather hazard (t=10..33 hazard)
    s8 = []
    for t in range(40):
        haz = 10 <= t <= 33
        s8.append(StepInput(
            occupancy=12 if haz else 5, max_occupancy=20,
            density_sqm=2.1 if haz else 0.8, density_limit=3.5,
            motion_anomaly=0.45 if haz else 0.12,
            flow_inconsistency=0.40 if haz else 0.12,
            zone_type="normal", reliability=1.0,
            environment=severe_env_fresh if haz else calm_env,
            gt_hazard=haz,
        ))
    scenarios["S8_severe_weather_fresh"] = s8

    # S9: Benign moderate crowd + STALE severe weather (all benign; staleness attenuation prevents false HIGH)
    scenarios["S9_stale_weather_benign"] = [
        StepInput(
            occupancy=9, max_occupancy=20, density_sqm=1.5, density_limit=3.5,
            motion_anomaly=0.38, flow_inconsistency=0.35,
            zone_type="normal", reliability=1.0, environment=severe_env_stale, gt_hazard=False,
        )
        for _ in range(40)
    ]

    # S10: Sustained entry_exit crush (t=8..35 hazard)
    s10 = []
    for t in range(40):
        haz = 8 <= t <= 35
        s10.append(StepInput(
            occupancy=16 if haz else 5, max_occupancy=20,
            density_sqm=3.3 if haz else 0.8, density_limit=3.5,
            motion_anomaly=0.75 if haz else 0.12,
            flow_inconsistency=0.80 if haz else 0.12,
            zone_type="entry_exit", reliability=1.0, environment=calm_env,
            gt_hazard=haz,
        ))
    scenarios["S10_sustained_exit_crush"] = s10

    return scenarios


def run_ablation() -> dict:
    scenarios = build_scenarios(seed=42)
    configs = {
        "A": "Occupancy-only baseline",
        "B": "Occupancy + Density",
        "C": "B + Motion + Flow",
        "D": "C + Zone Sensitivity",
        "E": "D + Temporal Persistence/EMA/Hysteresis (No Env)",
        "F": "E + Environment (No Staleness Attenuation)",
        "G": "Complete Production ATZRI (With 0.5x Staleness Attenuation)",
    }

    summary_rows = []
    per_scenario_rows = []
    score_distributions: dict[str, dict[str, list[float]]] = {}

    for cid, cname in configs.items():
        tp = fp = tn = fn = 0
        delays: list[int] = []
        total_level_flips = 0
        total_score_diffs: list[float] = []
        benign_scores: list[float] = []
        hazard_scores: list[float] = []

        for sname, steps in scenarios.items():
            if cid == "G":
                engine = ATZRIEngine()
            else:
                engine = AblationATZRIAdapter(cid)

            prev_level = None
            prev_score = None
            first_gt_haz = next((i for i, st in enumerate(steps) if st.gt_hazard), None)
            first_pred_haz = None
            s_tp = s_fp = s_tn = s_fn = s_flips = 0

            for idx, st in enumerate(steps):
                if cid == "G":
                    az = engine.assess_zone(
                        zone_id=sname, zone_name=sname, zone_type=st.zone_type,
                        occupancy=st.occupancy, max_occupancy=st.max_occupancy,
                        density_sqm=st.density_sqm, density_limit=st.density_limit,
                        motion_anomaly=st.motion_anomaly, flow_inconsistency=st.flow_inconsistency,
                        reliability=st.reliability, environment=st.environment,
                    )
                    score, level = az.score, az.level
                else:
                    score, level = engine.assess_zone(zone_id=sname, s=st)

                pred_haz = level in ("HIGH", "CRITICAL")
                if st.gt_hazard and pred_haz:
                    tp += 1; s_tp += 1
                elif (not st.gt_hazard) and pred_haz:
                    fp += 1; s_fp += 1
                elif (not st.gt_hazard) and (not pred_haz):
                    tn += 1; s_tn += 1
                else:
                    fn += 1; s_fn += 1

                if st.gt_hazard:
                    hazard_scores.append(score)
                else:
                    benign_scores.append(score)

                if first_gt_haz is not None and idx >= first_gt_haz and pred_haz and first_pred_haz is None:
                    first_pred_haz = idx

                if prev_level is not None and level != prev_level:
                    total_level_flips += 1
                    s_flips += 1
                if prev_score is not None:
                    total_score_diffs.append(abs(score - prev_score))
                prev_level = level
                prev_score = score

            if first_gt_haz is not None and first_pred_haz is not None:
                delays.append(first_pred_haz - first_gt_haz)

            per_scenario_rows.append({
                "config": cid, "scenario": sname,
                "tp": s_tp, "fp": s_fp, "tn": s_tn, "fn": s_fn,
                "level_flips": s_flips,
                "detected_hazard": first_pred_haz is not None if first_gt_haz is not None else None,
                "delay_steps": (first_pred_haz - first_gt_haz) if (first_gt_haz is not None and first_pred_haz is not None) else None,
            })

        sens = tp / (tp + fn) if (tp + fn) else 0.0
        spec = tn / (tn + fp) if (tn + fp) else 0.0
        prec = tp / (tp + fp) if (tp + fp) else 0.0
        f1 = (2 * prec * sens / (prec + sens)) if (prec + sens) else 0.0
        false_high_rate = fp / (fp + tn) if (fp + tn) else 0.0
        mean_delay = sum(delays) / len(delays) if delays else None
        mean_abs_step_delta = sum(total_score_diffs) / len(total_score_diffs) if total_score_diffs else 0.0

        summary_rows.append({
            "config": cid,
            "name": cname,
            "tp": tp, "fp": fp, "tn": tn, "fn": fn,
            "sensitivity": round(sens, 4),
            "specificity": round(spec, 4),
            "precision": round(prec, 4),
            "f1": round(f1, 4),
            "false_high_rate": round(false_high_rate, 4),
            "hazard_scenarios_detected": sum(1 for r in per_scenario_rows if r["config"] == cid and r["detected_hazard"] is True),
            "hazard_scenarios_total": 6,
            "mean_detection_delay_steps": round(mean_delay, 2) if mean_delay is not None else None,
            "total_level_flips": total_level_flips,
            "mean_abs_step_score_delta": round(mean_abs_step_delta, 2),
        })
        score_distributions[cid] = {
            "benign_mean": round(sum(benign_scores) / len(benign_scores), 2),
            "benign_max": round(max(benign_scores), 2),
            "hazard_mean": round(sum(hazard_scores) / len(hazard_scores), 2),
            "hazard_min": round(min(hazard_scores), 2),
        }

    out = {
        "stage": "11.2",
        "seed": 42,
        "num_scenarios": len(scenarios),
        "steps_per_scenario": 40,
        "total_steps_per_config": len(scenarios) * 40,
        "summary": summary_rows,
        "score_distributions": score_distributions,
        "per_scenario": per_scenario_rows,
    }
    with open("experiments/stage11/stage11_2_atzri_ablation.json", "w") as f:
        json.dump(out, f, indent=2)

    with open("experiments/stage11/stage11_2_atzri_ablation_summary.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0].keys()))
        writer.writeheader()
        writer.writerows(summary_rows)

    print(json.dumps(summary_rows, indent=2))
    return out


if __name__ == "__main__":
    run_ablation()
