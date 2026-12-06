"""Stage 12.5 — Isolated Mathematical Simulation of ATZRI EMA Smoothing & Hysteresis."""
from __future__ import annotations

import json
import os
import random
import statistics
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from vision.atzri import ATZRIEngine


def sim_sequence(raw_scores: list[float], alpha: float, use_hysteresis: bool = True) -> tuple[list[float], list[str]]:
    smooth_scores: list[float] = []
    levels: list[str] = []
    prev_s = raw_scores[0]
    prev_l = "LOW"
    for r in raw_scores:
        s = round((1.0 - alpha) * prev_s + alpha * r, 1)
        prev_s = s
        if use_hysteresis:
            lv = ATZRIEngine._level_with_hysteresis(s, prev_l)
        else:
            lv = "CRITICAL" if s >= 75 else "HIGH" if s >= 50 else "MODERATE" if s >= 25 else "LOW"
        prev_l = lv
        smooth_scores.append(s)
        levels.append(lv)
    return smooth_scores, levels


def main() -> None:
    alphas = [0.20, 0.35, 0.50, 0.70, 1.00]
    rng = random.Random(42)

    # 1. Sudden step: 10 steps at 20.0, then 25 steps at 80.0
    step_raw = [20.0] * 10 + [80.0] * 25
    # 2. Gradual ramp: 10 steps at 20.0, 20 steps ramping 20->80 (+3/step), 10 steps at 80.0
    ramp_raw = [20.0] * 10 + [20.0 + 3.0 * (i + 1) for i in range(20)] + [80.0] * 10
    # 3. Recovery: 10 steps at 80.0, then 30 steps at 20.0
    rec_raw = [80.0] * 10 + [20.0] * 30
    # 4. Noisy boundary around 48.0 (std ~ 3.5)
    noise_raw = [round(48.0 + rng.gauss(0.0, 3.5), 2) for _ in range(60)]
    noise_raw_sd = statistics.stdev(noise_raw)

    report = {}
    for a in alphas:
        # Step
        s_step, l_step = sim_sequence(step_raw, a)
        t_high_step = next((i - 10 for i, lv in enumerate(l_step) if i >= 10 and lv in ("HIGH", "CRITICAL")), None)
        t_crit_step = next((i - 10 for i, lv in enumerate(l_step) if i >= 10 and lv == "CRITICAL"), None)

        # Ramp (ramp crosses 50.0 at raw index 19 -> +30 from 20)
        s_ramp, l_ramp = sim_sequence(ramp_raw, a)
        raw_high_idx = next(i for i, v in enumerate(ramp_raw) if v >= 50.0)
        raw_crit_idx = next(i for i, v in enumerate(ramp_raw) if v >= 75.0)
        pred_high_idx = next((i for i, lv in enumerate(l_ramp) if lv in ("HIGH", "CRITICAL")), None)
        pred_crit_idx = next((i for i, lv in enumerate(l_ramp) if lv == "CRITICAL"), None)

        # Recovery (drops to 20.0 at index 10)
        s_rec, l_rec = sim_sequence(rec_raw, a)
        t_clear_high = next((i - 10 for i, lv in enumerate(l_rec) if i >= 10 and lv in ("MODERATE", "LOW")), None)
        t_to_low = next((i - 10 for i, lv in enumerate(l_rec) if i >= 10 and lv == "LOW"), None)

        # Noise
        s_noise, l_noise = sim_sequence(noise_raw, a, use_hysteresis=True)
        _, l_noise_nohyst = sim_sequence(noise_raw, a, use_hysteresis=False)
        noise_sd = statistics.stdev(s_noise)
        flips_hyst = sum(1 for i in range(1, len(l_noise)) if l_noise[i] != l_noise[i - 1])
        flips_nohyst = sum(1 for i in range(1, len(l_noise_nohyst)) if l_noise_nohyst[i] != l_noise_nohyst[i - 1])
        high_steps = sum(1 for lv in l_noise if lv in ("HIGH", "CRITICAL"))

        report[f"alpha_{a:.2f}"] = {
            "alpha": a,
            "step_time_to_HIGH_steps": t_high_step,
            "step_time_to_CRITICAL_steps": t_crit_step,
            "step_overshoot": round(max(0.0, max(s_step) - 80.0), 2),
            "ramp_lag_to_HIGH_steps": (pred_high_idx - raw_high_idx) if pred_high_idx is not None else None,
            "ramp_lag_to_CRITICAL_steps": (pred_crit_idx - raw_crit_idx) if pred_crit_idx is not None else None,
            "recovery_steps_to_clear_HIGH": t_clear_high,
            "recovery_steps_to_LOW": t_to_low,
            "noise_sd_ratio": round(noise_sd / noise_raw_sd, 3),
            "noise_level_flips_with_hyst": flips_hyst,
            "noise_level_flips_no_hyst": flips_nohyst,
            "noise_false_HIGH_steps": high_steps,
        }

    with open("experiments/stage12/stage12_5_ema_simulation.json", "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
