"""Phase 4: Advanced AI, Predictive Congestion, Anomaly Verification & Model Registry APIs."""
from __future__ import annotations

import json
from pathlib import Path

import time
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .audit import record_audit
from .db import get_db
from .models import AdminAccount, Zone
from .rbac import assert_camera_access, resolve_scoped_camera_ids
from .routes_auth import get_current_admin
from .vision_bridge import get_live_telemetry
from vision.ai_orchestrator import assess_camera_quality, get_model_registry
from vision.predictive_ai import (
    AdvancedDensityEstimator,
    CrowdAnomalyDetector,
    PredictiveCongestionEngine,
    ZoneObservation,
    compute_adaptive_atzri_v2,
    evaluate_early_warnings,
)

router = APIRouter(prefix="/api/v1/ai", tags=["ai-intelligence"])

_PREDICTOR = PredictiveCongestionEngine()
_ANOMALY_DETECTOR = CrowdAnomalyDetector()
_VERIFIED_ANOMALIES: dict[str, dict] = {}
_LAST_INTEL_SAMPLE: dict[str, float] = {}


def _build_zone_observation(z_live: dict, z_model: Zone | None, cam: dict) -> tuple[ZoneObservation, dict, str, float, float]:
    fps = float(cam.get("fps", 15.0) or 0.0)
    cam_status = str(cam.get("status", "online"))
    dropped = int(cam.get("dropped_frames", 0) or 0)
    blur = float(cam.get("blur_score", 80.0) or 80.0)
    cam_label, cam_q = assess_camera_quality(fps, blur, dropped, cam_status)
    area_sqm = float(z_model.area_sqm) if z_model and z_model.area_sqm else 25.0
    cap = int(z_model.max_occupancy) if z_model and z_model.max_occupancy else 50
    occ = int(z_live.get("occupancy", 0) or 0)
    density_info = AdvancedDensityEstimator.estimate(
        occupancy=occ,
        area_sqm=area_sqm,
        capacity=cap,
        is_calibrated=bool(z_live.get("is_calibrated", True)),
        fps=fps,
        blur_score=blur,
        dropped_frames=dropped,
        camera_status=cam_status,
    )
    obs = ZoneObservation(
        zone_id=z_live.get("zone_id", ""),
        occupancy=occ,
        capacity=cap,
        density_sqm=float(density_info["density_sqm"] or 0.0),
        inflow=int(z_live.get("zone_entries", 0) or 0),
        outflow=int(z_live.get("zone_exits", 0) or 0),
        avg_speed=float(z_live.get("avg_speed", 0.0) or 0.0),
        counterflow_ratio=float(z_live.get("counterflow_ratio", 0.0) or 0.0),
        stationary_accumulation=bool(z_live.get("stationary_accumulation", False)),
        env_risk=float(z_live.get("env_contribution", 0.0) or 0.0) / 15.0 if z_live.get("env_status") == "fresh" else None,
        env_quality=float(z_live.get("env_quality", 0.0) or 0.0),
        fps=fps,
        blur_score=blur,
        dropped_frames=dropped,
        camera_status=cam_status,
    )
    return obs, density_info, cam_label, cam_q, float(z_live.get("atzri_score", 0.0) or 0.0)


def record_zone_intelligence_samples(db: Session, *, min_interval_sec: float = 5.0) -> int:
    """Decoupled background sampler that feeds prediction and anomaly history without UI polling."""
    live = get_live_telemetry(db)
    zones_db = {z.id: z for z in db.query(Zone).all()}
    cams_by_id = {c["camera_id"]: c for c in live.get("cameras", [])}
    now = time.monotonic()
    recorded = 0
    for z_live in live.get("zones", []):
        zid = z_live.get("zone_id", "")
        if not zid or (now - _LAST_INTEL_SAMPLE.get(zid, 0.0)) < min_interval_sec:
            continue
        obs, _, _, _, _ = _build_zone_observation(z_live, zones_db.get(zid), cams_by_id.get(z_live.get("camera_id", ""), {}))
        _PREDICTOR.push_and_predict(obs)
        _ANOMALY_DETECTOR.evaluate(obs)
        _LAST_INTEL_SAMPLE[zid] = now
        recorded += 1
    return recorded


class AnomalyVerifyBody(BaseModel):
    decision: str = Field(pattern="^(confirmed|dismissed)$")
    note: str = Field(default="", max_length=500)


@router.get("/models")
def ai_models_status(admin: AdminAccount = Depends(get_current_admin)) -> dict:
    return get_model_registry().summary()


@router.get("/zones/intelligence")
def ai_zones_intelligence(
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    live = get_live_telemetry(db, camera_ids=cam_ids)
    zones_db = {z.id: z for z in db.query(Zone).all()}
    cams_by_id = {c["camera_id"]: c for c in live.get("cameras", [])}

    results = []
    for z_live in live.get("zones", []):
        zid = z_live.get("zone_id", "")
        cam = cams_by_id.get(z_live.get("camera_id", ""), {})
        obs, density_info, cam_label, cam_q, base_atzri = _build_zone_observation(z_live, zones_db.get(zid), cam)
        pred_info = _PREDICTOR.push_and_predict(obs)
        anom_info = _ANOMALY_DETECTOR.evaluate(obs)
        _LAST_INTEL_SAMPLE[zid] = time.monotonic()
        primary_prob = pred_info["horizons"][-1]["congestion_probability"] if pred_info["horizons"] else 0.0

        atzri_v2 = compute_adaptive_atzri_v2(
            base_atzri_score=base_atzri,
            base_components=z_live.get("atzri_components") or {},
            anomaly_score=float(anom_info["anomaly_score"]),
            congestion_prob=float(primary_prob),
            cam_quality_label=cam_label,
            cam_quality_factor=cam_q,
            env_status=str(z_live.get("env_status", "missing")),
        )

        results.append(
            {
                "zone_id": zid,
                "name": z_live.get("name", zid),
                "density": density_info,
                "prediction": pred_info,
                "anomaly": {
                    **anom_info,
                    "verification": _VERIFIED_ANOMALIES.get(zid),
                },
                "atzri_v2": atzri_v2,
                "early_warnings": evaluate_early_warnings(z_live, pred_info),
            }
        )
    return {"zones": results}


@router.post("/anomalies/{zone_id}/verify")
def verify_zone_anomaly(
    zone_id: str,
    body: AnomalyVerifyBody,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    zone = db.query(Zone).filter(Zone.id == zone_id).first()
    if zone:
        assert_camera_access(db, admin, zone.camera_id)
    elif getattr(admin, "role", "") != "super_admin":
        raise HTTPException(status_code=404, detail="Zone not found")
    record = {"decision": body.decision, "note": body.note.strip(), "verified_by": admin.username}
    _VERIFIED_ANOMALIES[zone_id] = record
    record_audit(
        db,
        actor=admin.username,
        action=f"ai.anomaly_{body.decision}",
        target_type="zone",
        target_id=zone_id,
        details=record,
        ip_address=request.client.host if request.client else "",
    )
    return {"zone_id": zone_id, **record}


@router.get("/benchmarks")
def get_ai_benchmarks(admin: AdminAccount = Depends(get_current_admin)) -> dict:
    docs_dir = Path(__file__).resolve().parents[2] / "docs"
    p4_file = docs_dir / "phase4_benchmark_results.json"
    inf_file = docs_dir / "inference_benchmark_results.json"
    return {
        "phase4_evaluation": json.loads(p4_file.read_text(encoding="utf-8")) if p4_file.is_file() else None,
        "inference_baseline": json.loads(inf_file.read_text(encoding="utf-8")) if inf_file.is_file() else None,
    }
