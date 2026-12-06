"""Stage 5.5: Explainable alert prioritization and priority sorting tests."""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient


def test_stage55_alert_prioritization_and_sorting(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_s55.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-stage55-key-32bytes")

    from backend.app.config import get_settings
    from backend.app import db as db_mod
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    get_settings.cache_clear()
    test_engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    db_mod.engine = test_engine
    db_mod.SessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    from backend.app.main import create_app

    app = create_app()
    with TestClient(app) as client:
        from backend.app.models import AdminAccount, Alert, AlertRule, Camera, CameraGroup, Venue, Zone
        from backend.app.security import create_token, hash_password

        with db_mod.SessionLocal() as db:
            v = Venue(id=str(uuid.uuid4()), name="V55", code="V55")
            db.add(v)
            db.flush()
            g = CameraGroup(id=str(uuid.uuid4()), venue_id=v.id, name="G55", kind="floor")
            db.add(g)
            db.flush()
            c = Camera(id=str(uuid.uuid4()), name="C55", source_type="file", source_uri_enc="", group_id=g.id)
            db.add(c)
            db.flush()
            z_norm = Zone(id=str(uuid.uuid4()), camera_id=c.id, name="Normal", zone_type="normal", polygon_norm=[[0, 0], [1, 0], [1, 1], [0, 1]])
            z_rest = Zone(id=str(uuid.uuid4()), camera_id=c.id, name="Restricted", zone_type="restricted", polygon_norm=[[0, 0], [1, 0], [1, 1], [0, 1]])
            db.add_all([z_norm, z_rest])
            db.flush()
            r1 = AlertRule(id=str(uuid.uuid4()), zone_id=z_norm.id, rule_type="overcrowding")
            r2 = AlertRule(id=str(uuid.uuid4()), zone_id=z_rest.id, rule_type="intrusion")
            db.add_all([r1, r2])
            db.flush()

            a_low = Alert(id=str(uuid.uuid4()), rule_id=r1.id, camera_id=c.id, zone_id=z_norm.id, alert_type="overcrowding", severity="info", status="open", explanation="Minor", created_at=datetime.now(timezone.utc))
            a_crit = Alert(id=str(uuid.uuid4()), rule_id=r2.id, camera_id=c.id, zone_id=z_rest.id, alert_type="intrusion", severity="critical", status="escalated", explanation="Restricted entry", created_at=datetime.now(timezone.utc) - timedelta(minutes=5))
            db.add_all([a_low, a_crit])
            db.add(AdminAccount(id=str(uuid.uuid4()), username="s55_admin", password_hash=hash_password("Pass1234!"), role="super_admin", is_active=True))
            db.commit()

        hdr = {"Authorization": f"Bearer {create_token('s55_admin', 'access', 3600)}"}
        r = client.get("/api/v1/alerts?sort_by=priority", headers=hdr)
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) == 2
        assert items[0]["alert_type"] == "intrusion"
        assert items[0]["priority_band"] in ("P1", "P2")
        assert items[0]["priority_score"] > items[1]["priority_score"]
        assert len(items[0]["priority_reasons"]) >= 3
