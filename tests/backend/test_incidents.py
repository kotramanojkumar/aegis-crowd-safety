"""Milestone 5 tests: Incident creation, strict lifecycle transitions, notes+attachments, and PDF report."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def authed_client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_path = tmp_path / "test_m5.sqlite3"
    monkeypatch.setenv("CS_DATABASE_URL", f"sqlite:///{db_path.as_posix()}")
    monkeypatch.setenv("CS_JWT_SECRET", "test-jwt-secret-milestone-5-key-32b")
    monkeypatch.setenv("CS_MEDIA_DIR", str(tmp_path / "media"))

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
    with TestClient(app) as tc:
        res = tc.post("/api/v1/auth/setup", json={"username": "operator", "password": "strong-password-123"})
        yield tc, res.json()["access_token"]

    test_engine.dispose()
    get_settings.cache_clear()


def test_incident_lifecycle_notes_and_pdf(authed_client):
    tc, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}

    # Manual creation
    create_res = tc.post(
        "/api/v1/incidents",
        headers=headers,
        json={"title": "Gate B Bottleneck", "severity": "critical", "summary": "Queue backed up"},
    )
    assert create_res.status_code == 201
    inc = create_res.json()
    inc_id = inc["id"]
    assert inc["status"] == "created"

    # Invalid transition: created -> resolved must fail (422)
    bad_tr = tc.post(f"/api/v1/incidents/{inc_id}/transition", headers=headers, json={"to_status": "resolved"})
    assert bad_tr.status_code == 422

    # Valid transitions: created -> acknowledged -> in_progress -> resolved
    assert tc.post(f"/api/v1/incidents/{inc_id}/transition", headers=headers, json={"to_status": "acknowledged"}).status_code == 200
    assert tc.post(f"/api/v1/incidents/{inc_id}/transition", headers=headers, json={"to_status": "in_progress"}).status_code == 200
    assert tc.post(f"/api/v1/incidents/{inc_id}/transition", headers=headers, json={"to_status": "resolved"}).status_code == 200

    # Add note with attachment
    note_res = tc.post(
        f"/api/v1/incidents/{inc_id}/notes",
        headers=headers,
        data={"note": "Opened secondary exit"},
        files={"file": ("evidence.txt", b"gate opened", "text/plain")},
    )
    assert note_res.status_code == 201
    assert note_res.json()["attachment_key"].startswith("attachments/")

    # PDF report
    pdf_res = tc.get(f"/api/v1/incidents/{inc_id}/report.pdf", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"] == "application/pdf"
    assert pdf_res.content.startswith(b"%PDF-1.4")


def test_phase31_alert_auto_incident_deduplication_and_correlation(authed_client):
    client, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}
    from backend.app.db import SessionLocal
    from backend.app.models import Alert
    from backend.app.routes_incidents import create_or_correlate_incident_from_alert

    with SessionLocal() as db:
        a1 = Alert(
            camera_id="cam-p31-1",
            zone_id="zone-gate-a",
            alert_type="overcrowding",
            severity="critical",
            status="open",
            explanation="Density exceeded 4.2 p/m2",
            measured_value=4.2,
            threshold_value=3.0,
        )
        db.add(a1)
        db.flush()
        inc1, created1 = create_or_correlate_incident_from_alert(
            db,
            a1,
            actor="vision",
            atzri_score=84.5,
            contributing_factors=["density_high", "bottleneck"],
            signal_confidence=0.91,
            signal_freshness="live",
        )
        db.commit()
        assert created1 is True
        assert inc1.status == "created"
        assert inc1.atzri_score == 84.5
        assert inc1.signal_confidence == 0.91
        assert inc1.signal_freshness == "live"

        # Second alert in same zone + category correlates instead of creating duplicate
        a2 = Alert(
            camera_id="cam-p31-1",
            zone_id="zone-gate-a",
            alert_type="overcrowding",
            severity="critical",
            status="open",
            explanation="Density climbed to 4.6 p/m2",
            measured_value=4.6,
            threshold_value=3.0,
        )
        db.add(a2)
        db.flush()
        inc2, created2 = create_or_correlate_incident_from_alert(
            db,
            a2,
            actor="vision",
            atzri_score=91.0,
            contributing_factors=["counterflow"],
            signal_confidence=0.95,
            signal_freshness="live",
        )
        db.commit()
        assert created2 is False
        assert inc2.id == inc1.id
        assert inc2.atzri_score == 91.0

    # Duplicate manual creation for same active zone + category returns 409
    dup = client.post(
        "/api/v1/incidents",
        headers=headers,
        json={
            "title": "Duplicate zone overcrowding",
            "incident_type": "overcrowding",
            "severity": "critical",
            "zone_id": "zone-gate-a",
        },
    )
    assert dup.status_code == 409


def test_phase31_lifecycle_optimistic_lock_assign_escalate_resolve_and_stats(authed_client):
    client, token = authed_client
    headers = {"Authorization": f"Bearer {token}"}
    res = client.post(
        "/api/v1/incidents",
        headers=headers,
        json={
            "title": "Stage B Bottleneck",
            "incident_type": "exit_congestion",
            "severity": "warning",
            "venue_id": "venue-alpha",
            "zone_id": "zone-stage-b",
            "atzri_score": 68.0,
            "contributing_factors": ["bottleneck", "heat_index"],
            "signal_confidence": 0.88,
            "signal_freshness": "live",
        },
    )
    assert res.status_code == 201
    inc = res.json()
    inc_id = inc["id"]
    v1 = inc["version"]

    # Invalid lifecycle transition -> 422
    bad_tr = client.post(
        f"/api/v1/incidents/{inc_id}/transition",
        headers=headers,
        json={"to_status": "resolved", "expected_version": v1},
    )
    assert bad_tr.status_code == 422

    # Stale expected_version -> 409
    stale = client.post(
        f"/api/v1/incidents/{inc_id}/acknowledge",
        headers=headers,
        json={"note": "Stale ack", "expected_version": v1 + 99},
    )
    assert stale.status_code == 409

    # Acknowledge
    ack = client.post(
        f"/api/v1/incidents/{inc_id}/acknowledge",
        headers=headers,
        json={"note": "Operator acknowledged", "expected_version": v1},
    )
    assert ack.status_code == 200
    assert ack.json()["status"] == "acknowledged"
    assert ack.json()["acknowledged_at"] is not None
    v2 = ack.json()["version"]
    assert v2 == v1 + 1

    # Assign
    assign = client.post(
        f"/api/v1/incidents/{inc_id}/assign",
        headers=headers,
        json={"assigned_to": "marshal-team-1", "expected_version": v2},
    )
    assert assign.status_code == 200
    assert assign.json()["status"] == "assigned"
    assert assign.json()["assigned_to"] == "marshal-team-1"
    v3 = assign.json()["version"]

    # Escalate
    esc = client.post(
        f"/api/v1/incidents/{inc_id}/escalate",
        headers=headers,
        json={"reason": "Queue spilling into corridor", "upgrade_severity": "critical", "expected_version": v3},
    )
    assert esc.status_code == 200
    assert esc.json()["escalation_level"] == 1
    assert esc.json()["severity"] == "critical"
    v4 = esc.json()["version"]

    # Frame/image uploads must be rejected on incident notes (privacy rule)
    img_res = client.post(
        f"/api/v1/incidents/{inc_id}/notes",
        headers=headers,
        data={"note": "Frame upload attempt"},
        files={"file": ("frame.jpg", b"fake-jpeg-bytes", "image/jpeg")},
    )
    assert img_res.status_code in (400, 422)

    # Resolve with summary
    resolved = client.post(
        f"/api/v1/incidents/{inc_id}/resolve",
        headers=headers,
        json={"resolution_summary": "Opened secondary exit lane and cleared bottleneck", "expected_version": v4},
    )
    assert resolved.status_code == 200
    r_data = resolved.json()
    assert r_data["status"] == "resolved"
    assert r_data["resolved_at"] is not None
    assert "secondary exit" in r_data["resolution_summary"].lower()

    # Filtering & search
    filtered = client.get(
        "/api/v1/incidents?venue_id=venue-alpha&severity=critical&status=resolved&q=Bottleneck",
        headers=headers,
    )
    assert filtered.status_code == 200
    assert any(item["id"] == inc_id for item in filtered.json()["items"])

    # Stats & MTTA/MTTR
    stats = client.get("/api/v1/incidents/stats?venue_id=venue-alpha", headers=headers)
    assert stats.status_code == 200
    st = stats.json()
    assert st["total"] >= 1
    assert st["escalated"] >= 1
    assert st["avg_mtta_sec"] is not None
    assert st["avg_mttr_sec"] is not None


def test_phase31_responder_cannot_create_incident(authed_client):
    client, _ = authed_client
    from backend.app.db import SessionLocal
    from backend.app.models import AdminAccount
    from backend.app.security import create_token, hash_password

    with SessionLocal() as db:
        if not db.query(AdminAccount).filter(AdminAccount.username == "responder_p31").first():
            db.add(
                AdminAccount(
                    username="responder_p31",
                    password_hash=hash_password("RespPass123!"),
                    role="responder",
                )
            )
            db.commit()

    resp_token = create_token(subject="responder_p31", token_type="access", ttl_sec=600)
    res = client.post(
        "/api/v1/incidents",
        headers={"Authorization": f"Bearer {resp_token}"},
        json={"title": "Unauthorized create", "severity": "warning"},
    )
    assert res.status_code == 403
