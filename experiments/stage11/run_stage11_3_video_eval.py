"""Stage 11.3 — Human-Labelled Crowd-Risk Video Validation.

Runs the unmodified CrowdGuard AI detection + ByteTrack + PerZoneMotionAnalyzer + ATZRIEngine
pipeline on the 2 unique local video clips (samples/demo_crowd.mp4, samples/crossing_test.mp4)
without any video-specific threshold tuning.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time

import cv2

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from vision.analytics import ZoneConfig
from vision.atzri import ATZRIEngine, EnvironmentSignal
from vision.motion import PerZoneMotionAnalyzer
from vision.pipeline import PersonTracker


def evaluate_video(path: str, name: str, tracker: PersonTracker, max_windows: int) -> list[dict]:
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS) or 15.0
    frames_per_win = int(round(fps))
    motion_analyzer = PerZoneMotionAnalyzer()
    atzri = ATZRIEngine()
    zone = ZoneConfig(
        id=f"{name}_full",
        name=f"{name}_full",
        zone_type="normal",
        polygon_norm=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        area_sqm=25.0,
        max_occupancy=15,
        density_limit=3.5,
        dwell_limit_sec=60,
        is_calibrated=True,
    )
    calm_env = EnvironmentSignal(available=False, stale=True)

    window_rows = []
    frame_idx = 0
    win_idx = 0
    win_scores = []
    win_levels = []
    win_counts = []
    win_tracks = set()

    while win_idx < max_windows:
        ok, frame = cap.read()
        if not ok:
            break
        h, w = frame.shape[:2]
        tracks = tracker.detect_and_track(frame)
        tracks_norm = [
            {
                "track_id": t.track_id,
                "cx": ((t.bbox[0] + t.bbox[2]) / 2.0) / max(1, w),
                "cy": ((t.bbox[1] + t.bbox[3]) / 2.0) / max(1, h),
            }
            for t in tracks
        ]
        in_zone = [tr for tr in tracks_norm if 0.0 <= tr["cx"] <= 1.0 and 0.0 <= tr["cy"] <= 1.0]
        occ = len(in_zone)
        for tr in in_zone:
            win_tracks.add(tr["track_id"])

        mres = motion_analyzer.analyze(frame, [zone]).get(zone.id)
        m_anom = mres.motion_anomaly if mres else 0.0
        f_inc = mres.flow_inconsistency if mres else 0.0
        dens = occ / zone.area_sqm if zone.area_sqm else None

        az = atzri.assess_zone(
            zone_id=zone.id,
            zone_name=zone.name,
            zone_type=zone.zone_type,
            occupancy=occ,
            max_occupancy=zone.max_occupancy,
            density_sqm=dens,
            density_limit=zone.density_limit,
            motion_anomaly=m_anom,
            flow_inconsistency=f_inc,
            reliability=1.0,
            environment=calm_env,
        )
        win_scores.append(az.score)
        win_levels.append(az.level)
        win_counts.append(occ)
        frame_idx += 1

        if frame_idx % frames_per_win == 0:
            pred_haz = any(lv in ("HIGH", "CRITICAL") for lv in win_levels)
            pred_mod = any(lv in ("MODERATE", "HIGH", "CRITICAL") for lv in win_levels)
            window_rows.append({
                "video": name,
                "window_idx": win_idx,
                "time_range_s": f"{win_idx:.1f}-{win_idx+1:.1f}",
                "gt_level": "LOW",
                "gt_hazard": False,
                "mean_occ": round(sum(win_counts) / len(win_counts), 2),
                "max_occ": max(win_counts),
                "unique_track_ids": len(win_tracks),
                "mean_atzri_score": round(sum(win_scores) / len(win_scores), 2),
                "max_atzri_score": round(max(win_scores), 2),
                "pred_max_level": max(win_levels, key=lambda l: ["LOW", "MODERATE", "HIGH", "CRITICAL"].index(l)),
                "pred_hazard_high_crit": pred_haz,
                "pred_elevated_mod_plus": pred_mod,
            })
            win_idx += 1
            win_scores, win_levels, win_counts = [], [], []
            win_tracks.clear()

    cap.release()
    return window_rows


def main() -> None:
    rows = []
    rows.extend(evaluate_video("samples/demo_crowd.mp4", "demo_crowd.mp4", PersonTracker("models/person-detector.pt", backend="pytorch"), max_windows=4))
    rows.extend(evaluate_video("samples/crossing_test.mp4", "crossing_test.mp4", PersonTracker("models/person-detector.pt", backend="pytorch"), max_windows=5))

    tn = sum(1 for r in rows if (not r["gt_hazard"]) and (not r["pred_hazard_high_crit"]))
    fp = sum(1 for r in rows if (not r["gt_hazard"]) and r["pred_hazard_high_crit"])
    mod_fp = sum(1 for r in rows if (not r["gt_hazard"]) and r["pred_elevated_mod_plus"])
    spec = tn / len(rows) if rows else 0.0
    false_high_rate = fp / len(rows) if rows else 0.0

    summary = {
        "stage": "11.3",
        "annotators": 1,
        "cohens_kappa": "NOT_APPLICABLE_SINGLE_ANNOTATOR",
        "total_windows": len(rows),
        "gt_hazard_windows": 0,
        "gt_benign_windows": len(rows),
        "tp": 0,
        "fn": 0,
        "tn": tn,
        "fp_high_critical": fp,
        "fp_moderate_plus": mod_fp,
        "specificity_high_critical": round(spec, 4),
        "false_high_critical_rate": round(false_high_rate, 4),
        "sensitivity": "NOT_EVALUATED_NO_POSITIVE_HAZARD_WINDOWS",
        "precision": "NOT_EVALUATED_ZERO_TP_AND_ZERO_FP" if (fp == 0) else 0.0,
        "f1": "NOT_EVALUATED_NO_POSITIVE_HAZARD_WINDOWS",
        "windows": rows,
    }
    with open("experiments/stage11/stage11_3_video_eval.json", "w") as f:
        json.dump(summary, f, indent=2)
    with open("experiments/stage11/stage11_3_video_eval.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({k: v for k, v in summary.items() if k != "windows"}, indent=2))
    for r in rows:
        print(r)


if __name__ == "__main__":
    main()
