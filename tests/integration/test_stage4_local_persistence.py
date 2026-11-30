"""Stage 4 local SQLite persistence & restart-survival tests."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pytest

from backend.contracts import IncidentStatus, Role, SourceType, TelemetryCountEvent, ZoneType
from backend.database import get_database_backend_name, get_repository
from backend.sqlite_repo import SQLiteAegisRepository


def test_sqlite_repository_persists_across_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    db_file = tmp_path / "aegis_local_test.db"
    repo1 = SQLiteAegisRepository(db_file)

    zone = repo1.create_zone(
        code="z-ghat-1",
        name="Main Ghat",
        zone_type=ZoneType.water_edge,
        capacity=100,
        area_m2=50.0,
        polygon=[[12.97, 77.59], [12.971, 77.59], [12.971, 77.591]],
    )
    cam = repo1.create_camera(
        zone_id=zone.id,
        code="cam-usb-0",
        name="USB Webcam",
        source_type=SourceType.USB,
        source_uri="0",
        lat=12.9705,
        lon=77.5905,
    )
    repo1.set_camera_calibration(
        cam.id,
        homography_matrix=[[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        is_calibrated=True,
    )
    inc = repo1.create_incident(
        zone_id=zone.id,
        severity="high",
        title="Test Crowd Surge",
        lat=12.9705,
        lon=77.5905,
    )
    repo1.transition_incident(inc.id, target_status=IncidentStatus.Acknowledged)
    resp = repo1.create_responder(
        username="med-local",
        full_name="Local Medic",
        role=Role.medical,
        is_available=True,
    )
    repo1.update_responder_location(
        resp.id,
        gps_consent=True,
        lat=12.9706,
        lon=77.5906,
        location_updated_at=datetime.now(timezone.utc),
    )
    repo1.record_telemetry(
        TelemetryCountEvent(
            zone_id=zone.id,
            camera_id=cam.id,
            ts=datetime.now(timezone.utc),
            person_count=42,
            uncertainty_low=39.0,
            uncertainty_high=45.0,
            density_p_m2=0.84,
            correction_source="tripwire_flow",
            is_simulated=False,
        )
    )
    repo1.append_audit_log(
        actor_id="admin",
        actor_role="admin",
        action="local.test",
        resource_type="zone",
        resource_id=zone.id,
    )

    # Simulate full process restart with a fresh SQLiteAegisRepository instance
    repo2 = SQLiteAegisRepository(db_file)
    zones = repo2.list_zones()
    assert len(zones) == 1
    assert zones[0].current_count == 42
    assert zones[0].density_p_m2 == pytest.approx(0.84)

    cams = repo2.list_cameras()
    assert len(cams) == 1
    assert cams[0].homography_matrix is not None

    incs = repo2.list_incidents()
    assert len(incs) == 1
    assert incs[0].status == IncidentStatus.Acknowledged

    resps = repo2.list_responders()
    assert len(resps) == 1
    assert resps[0].gps_consent is True

    history = repo2.list_count_history(zone_id=zone.id)
    assert len(history) == 1
    assert history[0].person_count == 42

    audits = repo2.list_audit_logs()
    assert len(audits) == 1
    assert audits[0].action == "local.test"

    # Verify get_repository() factory wires SQLite when AEGIS_DATABASE_URL is set
    monkeypatch.setenv("AEGIS_DATABASE_URL", f"sqlite:///{db_file.as_posix()}")
    assert get_database_backend_name() == "sqlite"
    assert isinstance(get_repository(), SQLiteAegisRepository)
