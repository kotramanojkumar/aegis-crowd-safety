"""SQLAlchemy 2 ORM models for CrowdSafety."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_uuid() -> str:
    return str(uuid.uuid4())


class AdminAccount(Base):
    __tablename__ = "admin_account"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    username: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    email: Mapped[str] = mapped_column(String(254), default="")
    accepted_terms: Mapped[bool] = mapped_column(Boolean, default=False)
    role: Mapped[str] = mapped_column(String(32), default="operator")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    totp_secret_enc: Mapped[str] = mapped_column(String(255), default="")
    totp_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class VenueSettings(Base):
    __tablename__ = "venue_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    venue_name: Mapped[str] = mapped_column(String(120), default="CrowdSafety Venue")
    event_mode: Mapped[str] = mapped_column(String(32), default="normal")
    retention_days: Mapped[int] = mapped_column(Integer, default=14)
    blur_faces: Mapped[bool] = mapped_column(Boolean, default=False)
    default_density_limit: Mapped[float] = mapped_column(Float, default=3.5)
    notification_config_enc: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor: Mapped[str] = mapped_column(String(64), nullable=False)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(40), default="system")
    target_id: Mapped[str] = mapped_column(String(64), default="")
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class Venue(Base):
    __tablename__ = "venues"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), default="CrowdSafety Venue")
    venue_type: Mapped[str] = mapped_column(String(40), default="hall")
    address: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class CameraGroup(Base):
    __tablename__ = "camera_groups"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="CASCADE"), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), default="floor")  # floor | zone | area | building
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    floor_plan_image: Mapped[str] = mapped_column(String(255), default="")
    area_m2: Mapped[float | None] = mapped_column(Float, nullable=True)
    capacity_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Camera(Base):
    __tablename__ = "cameras"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    group_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("camera_groups.id", ondelete="SET NULL"), nullable=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)  # rtsp|http|onvif|webcam|file|mobile
    source_uri_enc: Mapped[str] = mapped_column(Text, default="")
    mount_type: Mapped[str] = mapped_column(String(24), default="fixed")  # fixed|situational_view
    floor_label: Mapped[str] = mapped_column(String(64), default="Ground Floor")
    map_position: Mapped[dict] = mapped_column(JSON, default=lambda: {"x": 0.5, "y": 0.5})
    max_limit: Mapped[int] = mapped_column(Integer, default=50)
    warning_pct: Mapped[int] = mapped_column(Integer, default=70)
    critical_pct: Mapped[int] = mapped_column(Integer, default=90)
    gps_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    gps_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="offline")
    fps: Mapped[float] = mapped_column(Float, default=0.0)
    latency_ms: Mapped[float] = mapped_column(Float, default=0.0)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    zones: Mapped[list["Zone"]] = relationship(back_populates="camera", cascade="all, delete-orphan")
    tripwires: Mapped[list["Tripwire"]] = relationship(back_populates="camera", cascade="all, delete-orphan")


class MobilePairing(Base):
    __tablename__ = "mobile_pairings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    camera_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    used: Mapped[bool] = mapped_column(Boolean, default=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Zone(Base):
    __tablename__ = "zones"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    camera_id: Mapped[str] = mapped_column(String(36), ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    zone_type: Mapped[str] = mapped_column(String(24), default="normal")  # normal|danger|restricted|entry_exit|monitoring
    polygon_norm: Mapped[list] = mapped_column(JSON, default=list)
    area_sqm: Mapped[float] = mapped_column(Float, default=20.0)
    max_occupancy: Mapped[int] = mapped_column(Integer, default=30)
    density_limit: Mapped[float] = mapped_column(Float, default=3.5)
    dwell_limit_sec: Mapped[int] = mapped_column(Integer, default=60)
    is_calibrated: Mapped[bool] = mapped_column(Boolean, default=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    camera: Mapped["Camera"] = relationship(back_populates="zones")
    rules: Mapped[list["AlertRule"]] = relationship(back_populates="zone", cascade="all, delete-orphan")


class Tripwire(Base):
    __tablename__ = "tripwires"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    camera_id: Mapped[str] = mapped_column(String(36), ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    line_norm: Mapped[list] = mapped_column(JSON, default=list)
    direction_vec: Mapped[list] = mapped_column(JSON, default=lambda: [0.0, -1.0])
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    camera: Mapped["Camera"] = relationship(back_populates="tripwires")


class AlertRule(Base):
    __tablename__ = "alert_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    zone_id: Mapped[str] = mapped_column(String(36), ForeignKey("zones.id", ondelete="CASCADE"), nullable=False)
    rule_type: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), default="warning")
    params: Mapped[dict] = mapped_column(JSON, default=dict)
    schedule_cron: Mapped[dict] = mapped_column(JSON, default=dict)
    cooldown_sec: Mapped[int] = mapped_column(Integer, default=30)
    escalate_after_sec: Mapped[int] = mapped_column(Integer, default=180)
    muted: Mapped[bool] = mapped_column(Boolean, default=False)

    zone: Mapped["Zone"] = relationship(back_populates="rules")


class Alert(Base):
    __tablename__ = "alerts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    rule_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("alert_rules.id", ondelete="SET NULL"), nullable=True)
    camera_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    zone_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("zones.id", ondelete="SET NULL"), nullable=True)
    alert_type: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    measured_value: Mapped[float] = mapped_column(Float, default=0.0)
    threshold_value: Mapped[float] = mapped_column(Float, default=0.0)
    snapshot_key: Mapped[str] = mapped_column(String(255), default="")
    clip_key: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False)
    alert_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("alerts.id", ondelete="SET NULL"), nullable=True)
    camera_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    zone_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("zones.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    incident_type: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="created")
    summary: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    events: Mapped[list["IncidentEvent"]] = relationship(back_populates="incident", cascade="all, delete-orphan")


class IncidentEvent(Base):
    __tablename__ = "incident_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_id: Mapped[str] = mapped_column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    actor_label: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="")
    attachment_key: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    incident: Mapped["Incident"] = relationship(back_populates="events")


class Responder(Base):
    __tablename__ = "responders"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    team: Mapped[str] = mapped_column(String(24), nullable=False)  # security|medical|fire|police
    phone: Mapped[str] = mapped_column(String(32), default="")
    email: Mapped[str] = mapped_column(String(120), default="")
    telegram_chat_id: Mapped[str] = mapped_column(String(64), default="")
    available: Mapped[bool] = mapped_column(Boolean, default=True)


class ResponderDispatch(Base):
    __tablename__ = "responder_dispatches"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_id: Mapped[str] = mapped_column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False)
    responder_id: Mapped[str] = mapped_column(String(36), ForeignKey("responders.id", ondelete="CASCADE"), nullable=False)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending")  # pending|accepted|declined|reached
    eta_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    responded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class OccupancySnapshot(Base):
    __tablename__ = "occupancy_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    camera_id: Mapped[str] = mapped_column(String(36), ForeignKey("cameras.id", ondelete="CASCADE"), nullable=False)
    zone_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("zones.id", ondelete="SET NULL"), nullable=True)
    occupancy: Mapped[int] = mapped_column(Integer, default=0)
    entries_count: Mapped[int] = mapped_column(Integer, default=0)
    exits_count: Mapped[int] = mapped_column(Integer, default=0)
    density_sqm: Mapped[float] = mapped_column(Float, default=0.0)
    avg_speed: Mapped[float] = mapped_column(Float, default=0.0)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    __table_args__ = (
        Index("ix_snapshots_zone_time", "zone_id", "captured_at"),
        Index("ix_snapshots_cam_time", "camera_id", "captured_at"),
    )
