"""Unit tests verifying PostgreSQL + PostGIS DDL invariants in 001_initial_schema.sql."""

from __future__ import annotations

import re
from pathlib import Path

SCHEMA_PATH = (
    Path(__file__).resolve().parents[2]
    / "backend"
    / "migrations"
    / "001_initial_schema.sql"
)


def _read_schema() -> str:
    return SCHEMA_PATH.read_text(encoding="utf-8")


def test_schema_file_exists_and_enables_postgis() -> None:
    sql = _read_schema()
    assert "CREATE EXTENSION IF NOT EXISTS postgis;" in sql


def test_all_nine_tables_present() -> None:
    sql = _read_schema()
    expected_tables = [
        "zones",
        "cameras",
        "camera_sources",
        "counts",
        "incidents",
        "responders",
        "responder_availability",
        "notification_state",
        "audit_logs",
    ]
    for table in expected_tables:
        pattern = rf"CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+{table}\s*\("
        assert re.search(pattern, sql, re.IGNORECASE), f"Missing table: {table}"


def test_spatial_srid_4326_and_gist_indexes() -> None:
    sql = _read_schema()
    assert "geometry(Polygon, 4326)" in sql
    assert "geometry(Point, 4326)" in sql

    expected_gist_indexes = [
        "idx_zones_geom",
        "idx_cameras_location",
        "idx_incidents_location",
        "idx_responders_location",
    ]
    for idx_name in expected_gist_indexes:
        pattern = rf"CREATE\s+INDEX\s+IF\s+NOT\s+EXISTS\s+{idx_name}\s+ON\s+\w+\s+USING\s+GIST"
        assert re.search(pattern, sql, re.IGNORECASE), f"Missing GIST index: {idx_name}"


def test_camera_sources_incidents_responders_and_audit_logs_invariants() -> None:
    sql = _read_schema()
    assert "is_simulated BOOLEAN NOT NULL" in sql
    assert "credentials_ciphertext BYTEA" in sql

    for status_val in ("Created", "Notified", "Acknowledged", "Assigned", "Resolved"):
        assert f"'{status_val}'" in sql

    assert "gps_consent BOOLEAN NOT NULL DEFAULT FALSE" in sql
    assert "location_updated_at TIMESTAMPTZ" in sql
    assert "BEFORE UPDATE OR DELETE ON audit_logs" in sql


def test_zero_video_frame_or_image_columns() -> None:
    sql = _read_schema()
    # Strip SQL comments before checking column definitions
    non_comment_lines = [
        line for line in sql.splitlines() if not line.lstrip().startswith("--")
    ]
    body = "\n".join(non_comment_lines).lower()
    for forbidden in ("frame", "video", "image_data", "raw_frame", "jpeg", "png"):
        assert forbidden not in body, f"Forbidden media term '{forbidden}' found in DDL"
