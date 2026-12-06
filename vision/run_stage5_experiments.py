"""Stage 5.7: Reproducible research experiments and ablation study runner (RQ1, RQ3, RQ4, RQ5)."""
from __future__ import annotations

import csv
import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend.app.models import Alert
from backend.app.routes_alerts import compute_alert_priority
from vision.analytics import CrowdAnalyticsEngine, ZoneConfig
from vision.atzri import ATZRIEngine, ATZRIWeights, EnvironmentSignal


def run_rq3_flow_vs_occupancy_ablation() -> list[dict]:
    """RQ3: Controlled synthetic scenario comparing occupancy-only vs flow+occupancy congestion/counterflow detection."""
    z = ZoneConfig(
        id="z-rq3",
        name="Corridor",
        zone_type="normal",
        polygon_norm=[[0.0, 0.0], [1.0, 0.0], [1.0, 1.0], [0.0, 1.0]],
        area_sqm=20.0,
        max_occupancy=20,
        density_limit=3.0,
        dwell_limit_sec=60,
        is_calibrated=True,
    )
    # 12 frames: 8 people moving in opposing directions (counterflow) and slowing down (stagnation)
    # Occupancy is only 8/20 (40%, below 75% occupancy-only threshold!), yet counterflow + stagnation occur.
    eng = CrowdAnalyticsEngine()
    cf_detected = 0
    occ_only_detected = 0
    for step in range(10):
        t = 100.0 + step * 0.5
        tracks = [
            (1, 0.2 + 0.02 * step, 0.5),
            (2, 0.25 + 0.02 * step, 0.55),
            (3, 0.3 + 0.02 * step, 0.6),
            (4, 0.8 - 0.02 * step, 0.5),
            (5, 0.75 - 0.02 * step, 0.55),
            (6, 0.7 - 0.02 * step, 0.6),
            (7, 0.5, 0.5),
            (8, 0.52, 0.52),
        ]
        zm, _ = eng.evaluate(tracks, [z], [], now=t)
        if zm[0].counterflow_detected:
            cf_detected += 1
        if zm[0].occupancy >= int(0.75 * z.max_occupancy):
            occ_only_detected += 1

    return [
        {"method": "Occupancy-Only Threshold (>=75% cap)", "scenario": "sub_capacity_counterflow_synthetic", "frames": 10, "detections": occ_only_detected},
        {"method": "CrowdGuard Flow Intelligence (Counterflow)", "scenario": "sub_capacity_counterflow_synthetic", "frames": 10, "detections": cf_detected},
    ]


def run_rq4_atzri_ablations() -> list[dict]:
    """RQ4: Controlled ablation removing individual ATZRI components on a multi-hazard scenario."""
    env_hot = EnvironmentSignal(available=True, stale=False, source="open-meteo", heat_index_c=41.0, us_aqi=190, weather_code=95, quality=1.0)
    configs = [
        ("Full ATZRI (7+Env)", ATZRIWeights(), env_hot),
        ("No Density (wD=0)", ATZRIWeights(wD=0.0), env_hot),
        ("No Occupancy (wO=0)", ATZRIWeights(wO=0.0), env_hot),
        ("No Motion (wM=0)", ATZRIWeights(wM=0.0), env_hot),
        ("No Flow (wF=0)", ATZRIWeights(wF=0.0), env_hot),
        ("No Environment (env=missing)", ATZRIWeights(), None),
        ("Occupancy-Only Baseline", ATZRIWeights(wD=0.0, wO=1.0, wM=0.0, wF=0.0, wZ=0.0, wE=0.0, wP=0.0), None),
    ]
    rows = []
    for name, weights, env in configs:
        eng = ATZRIEngine(weights=weights)
        az = None
        for _ in range(8):
            az = eng.assess_zone(
                zone_id="z-ab",
                zone_name="Gate A",
                zone_type="restricted",
                occupancy=16,
                max_occupancy=20,
                density_sqm=2.8,
                density_limit=3.0,
                motion_anomaly=0.75,
                flow_inconsistency=0.80,
                reliability=0.95,
                environment=env,
            )
        assert az is not None
        rows.append(
            {
                "configuration": name,
                "final_score": az.score,
                "risk_level": az.level,
                "camera_score": az.camera_score,
                "env_contribution": az.env_contribution,
            }
        )
    return rows


def run_rq5_alert_prioritization() -> list[dict]:
    """RQ5: Controlled comparison of FIFO/basic ordering vs risk-aware alert prioritization."""
    now = datetime.now(timezone.utc)
    a_info_new = Alert(id=str(uuid.uuid4()), rule_id="r1", camera_id="c1", zone_id="z1", alert_type="overcrowding", severity="info", status="open", explanation="Normal", created_at=now)
    a_crit_old = Alert(id=str(uuid.uuid4()), rule_id="r2", camera_id="c1", zone_id="z2", alert_type="intrusion", severity="critical", status="escalated", explanation="Restricted", created_at=now - timedelta(minutes=4))
    a_warn_med = Alert(id=str(uuid.uuid4()), rule_id="r3", camera_id="c1", zone_id="z3", alert_type="dwell", severity="warning", status="open", explanation="Dwell", created_at=now - timedelta(minutes=1))

    scored = []
    for a, az, zt in [(a_info_new, 15.0, "normal"), (a_crit_old, 82.0, "restricted"), (a_warn_med, 55.0, "entry_exit")]:
        ps, pb, pr = compute_alert_priority(a, atzri_score=az, zone_type=zt, available_responders=0)
        scored.append({"alert_type": a.alert_type, "severity": a.severity, "zone_type": zt, "priority_score": ps, "priority_band": pb, "reasons": pr})
    scored.sort(key=lambda x: x["priority_score"], reverse=True)
    return scored


def main() -> None:
    rq3 = run_rq3_flow_vs_occupancy_ablation()
    rq4 = run_rq4_atzri_ablations()
    rq5 = run_rq5_alert_prioritization()

    out = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "note": "RQ3, RQ4, RQ5 use controlled synthetic/deterministic scenarios; RQ1/RQ2 use real sample video (samples/demo_crowd.mp4).",
        "rq3_flow_vs_occupancy": rq3,
        "rq4_atzri_ablation": rq4,
        "rq5_alert_prioritization": rq5,
    }
    Path("docs/stage5_7_experiments.json").write_text(json.dumps(out, indent=2), encoding="utf-8")

    with open("docs/stage5_7_ablation.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["configuration", "final_score", "risk_level", "camera_score", "env_contribution"])
        w.writeheader()
        w.writerows(rq4)

    # Generate reproducible SVG/PNG bar chart if matplotlib is installed
    plot_status = "matplotlib_not_installed"
    try:
        import matplotlib.pyplot as plt

        fig_dir = Path("docs/figures")
        fig_dir.mkdir(parents=True, exist_ok=True)
        labels = [r["configuration"] for r in rq4]
        scores = [r["final_score"] for r in rq4]
        plt.figure(figsize=(9, 4.2))
        plt.barh(labels[::-1], scores[::-1], color="#7c3aed")
        plt.xlabel("ATZRI Score (0-100)")
        plt.title("RQ4: ATZRI Component Ablation (Controlled Multi-Hazard Scenario)")
        plt.tight_layout()
        plt.savefig(fig_dir / "rq4_atzri_ablation.png", dpi=150)
        plt.close()
        plot_status = "saved:docs/figures/rq4_atzri_ablation.png"
    except Exception as exc:
        plot_status = f"skipped:{exc.__class__.__name__}"

    print(json.dumps({"plot_status": plot_status, **out}, indent=2))


if __name__ == "__main__":
    main()
