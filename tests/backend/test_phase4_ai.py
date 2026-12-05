"""Phase 4 tests: Density estimation, Predictive Congestion, Anomaly Detection, Adaptive ATZRI v2, Orchestrator & Privacy."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vision.ai_orchestrator import ConfidenceEnvelope, assess_camera_quality, get_model_registry
from vision.benchmark_phase4 import run_benchmark
from vision.predictive_ai import (
    AdvancedDensityEstimator,
    CrowdAnomalyDetector,
    PredictiveCongestionEngine,
    ZoneObservation,
    compute_adaptive_atzri_v2,
)


def test_density_estimator_uncertainty_and_heatmap():
    res = AdvancedDensityEstimator.estimate(
        occupancy=40,
        area_sqm=10.0,
        capacity=50,
        is_calibrated=True,
        track_points_norm=[(0.1, 0.1), (0.9, 0.9), (0.5, 0.5)],
        fps=18.0,
        blur_score=85.0,
        dropped_frames=0,
        camera_status="online",
    )
    assert res["density_sqm"] == 4.0
    assert res["occupancy_uncertainty_plus_minus"] >= 0.5
    assert len(res["heatmap_4x4"]) == 4
    assert res["envelope"]["model_id"] == "crowd-density-v2"

    # Low camera quality reduces confidence
    poor = AdvancedDensityEstimator.estimate(
        occupancy=40,
        area_sqm=10.0,
        capacity=50,
        is_calibrated=False,
        fps=2.0,
        blur_score=20.0,
        dropped_frames=20,
        camera_status="degraded",
    )
    assert poor["envelope"]["confidence"] < res["envelope"]["confidence"]
    assert poor["envelope"]["camera_quality"] == "poor"


def test_predictive_congestion_horizons_and_anomaly_detection():
    pred_engine = PredictiveCongestionEngine()
    anom_engine = CrowdAnomalyDetector()

    for i in range(8):
        obs = ZoneObservation("z-p4", 10 + i, 40, (10 + i) / 20.0, 4, 1, 0.7, 0.1, False)
        pred = pred_engine.push_and_predict(obs)
        anom = anom_engine.evaluate(obs)

    assert len(pred["horizons"]) == 3
    assert [h["horizon_min"] for h in pred["horizons"]] == [1, 3, 5]
    assert pred["envelope"]["confidence"] > 0.4

    # Sudden spike triggers aggregate anomaly requiring operator verification
    spike_obs = ZoneObservation("z-p4", 38, 40, 1.9, 10, 0, 0.1, 0.65, True)
    spike_anom = anom_engine.evaluate(spike_obs)
    assert spike_anom["anomaly_detected"] is True
    assert spike_anom["requires_operator_verification"] is True

    # Degraded camera suppresses false-positive anomaly trigger
    noisy_obs = ZoneObservation("z-p4", 38, 40, 1.9, 10, 0, 0.1, 0.65, True, fps=2.0, blur_score=15.0, dropped_frames=20, camera_status="degraded")
    noisy_anom = anom_engine.evaluate(noisy_obs)
    assert noisy_anom["anomaly_detected"] is False


def test_adaptive_atzri_v2_and_benchmark_ablation():
    v2 = compute_adaptive_atzri_v2(
        base_atzri_score=65.0,
        base_components={"D": 0.7},
        anomaly_score=0.8,
        congestion_prob=0.75,
        cam_quality_label="good",
        cam_quality_factor=0.95,
        env_status="fresh",
    )
    assert v2["atzri_version"] == "2.0-adaptive"
    assert v2["score"] > 65.0
    assert v2["predictive_boost"] <= 8.0
    assert v2["anomaly_boost"] <= 7.0

    bench = run_benchmark()
    assert "F_confidence_aware_adaptive" in bench["ablation_results"]
    assert bench["ablation_results"]["F_confidence_aware_adaptive"]["false_positive_rate"] <= bench["ablation_results"]["E_adaptive_multi_signal"]["false_positive_rate"]


def test_phase4_ai_api_endpoints(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_p4.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-phase4-key-32bytes!")

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from backend.app import db as db_mod
    from backend.app.config import get_settings

    get_settings.cache_clear()
    eng = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = eng
    db_mod.SessionLocal = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as tc:
        tok = tc.post("/api/v1/auth/setup", json={"username": "ai_admin", "password": "strong-password-123"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}

        models_res = tc.get("/api/v1/ai/models", headers=h)
        assert models_res.status_code == 200
        assert len(models_res.json()["models"]) >= 5

        intel_res = tc.get("/api/v1/ai/zones/intelligence", headers=h)
        assert intel_res.status_code == 200

        ver_res = tc.post("/api/v1/ai/anomalies/zone-1/verify", headers=h, json={"decision": "dismissed", "note": "Normal dispersal"})
        assert ver_res.status_code == 200
        assert ver_res.json()["decision"] == "dismissed"

        bench_res = tc.get("/api/v1/ai/benchmarks", headers=h)
        assert bench_res.status_code == 200

    eng.dispose()
    get_settings.cache_clear()
