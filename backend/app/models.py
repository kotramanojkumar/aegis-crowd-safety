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
    organization_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    venue_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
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
    organization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True, index=True)
    code: Mapped[str] = mapped_column(String(48), default="")
    name: Mapped[str] = mapped_column(String(120), default="CrowdSafety Venue")
    venue_type: Mapped[str] = mapped_column(String(40), default="hall")
    address: Mapped[str] = mapped_column(String(255), default="")
    latitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    longitude: Mapped[float | None] = mapped_column(Float, nullable=True)
    capacity: Mapped[int] = mapped_column(Integer, default=500)
    operating_status: Mapped[str] = mapped_column(String(24), default="active")  # active|standby|maintenance|closed
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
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
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True)
    camera_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("cameras.id", ondelete="SET NULL"), nullable=True)
    zone_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("zones.id", ondelete="SET NULL"), nullable=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    incident_type: Mapped[str] = mapped_column(String(32), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="created")
    summary: Mapped[str] = mapped_column(Text, default="")
    atzri_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    contributing_factors: Mapped[list] = mapped_column(JSON, default=list)
    signal_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    signal_freshness: Mapped[str] = mapped_column(String(32), default="unknown")
    assigned_to: Mapped[str] = mapped_column(String(120), default="")
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    resolution_summary: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[int] = mapped_column(Integer, default=1)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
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
    account_username: Mapped[str] = mapped_column(String(64), default="", index=True)
    role: Mapped[str] = mapped_column(String(32), default="responder")  # responder|supervisor|security|medical|technical
    team: Mapped[str] = mapped_column(String(32), nullable=False)  # security|medical|crowd_management|technical_operations|emergency_supervisors|venue_administrators|fire|police
    phone: Mapped[str] = mapped_column(String(32), default="")
    email: Mapped[str] = mapped_column(String(120), default="")
    telegram_chat_id: Mapped[str] = mapped_column(String(64), default="")
    skills: Mapped[list] = mapped_column(JSON, default=list)
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True, index=True)
    assigned_zones: Mapped[list] = mapped_column(JSON, default=list)
    availability_status: Mapped[str] = mapped_column(String(24), default="available", index=True)  # available|assigned|busy|unavailable|off_duty
    active_assignment_count: Mapped[int] = mapped_column(Integer, default=0)
    account_status: Mapped[str] = mapped_column(String(16), default="active")  # active|inactive
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    current_zone_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    location_sharing_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    location_confidence: Mapped[str] = mapped_column(String(24), default="manual")
    location_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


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


class ResponsePlaybook(Base):
    __tablename__ = "response_playbooks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    incident_category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), default="all", index=True)  # info|warning|critical|all
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True, index=True)
    is_default_template: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    active_version: Mapped[int] = mapped_column(Integer, default=1)
    escalation_minutes: Mapped[int] = mapped_column(Integer, default=5)
    reminder_minutes: Mapped[int] = mapped_column(Integer, default=3)
    created_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    versions: Mapped[list["PlaybookVersion"]] = relationship(back_populates="playbook", cascade="all, delete-orphan")


class PlaybookVersion(Base):
    __tablename__ = "playbook_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    playbook_id: Mapped[str] = mapped_column(String(36), ForeignKey("response_playbooks.id", ondelete="CASCADE"), nullable=False, index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    notes: Mapped[str] = mapped_column(Text, default="")
    escalation_conditions: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    playbook: Mapped["ResponsePlaybook"] = relationship(back_populates="versions")
    steps: Mapped[list["PlaybookStep"]] = relationship(back_populates="version", cascade="all, delete-orphan")


class PlaybookStep(Base):
    __tablename__ = "playbook_steps"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    version_id: Mapped[str] = mapped_column(String(36), ForeignKey("playbook_versions.id", ondelete="CASCADE"), nullable=False, index=True)
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    instruction: Mapped[str] = mapped_column(Text, default="")
    responsible_role: Mapped[str] = mapped_column(String(32), default="operator")  # operator|supervisor|security|medical|technical
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=5)
    is_advisory: Mapped[bool] = mapped_column(Boolean, default=True)

    version: Mapped["PlaybookVersion"] = relationship(back_populates="steps")


class PlaybookExecution(Base):
    __tablename__ = "playbook_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_id: Mapped[str] = mapped_column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    playbook_id: Mapped[str] = mapped_column(String(36), ForeignKey("response_playbooks.id", ondelete="CASCADE"), nullable=False, index=True)
    version_id: Mapped[str] = mapped_column(String(36), ForeignKey("playbook_versions.id", ondelete="CASCADE"), nullable=False)
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(24), default="active")  # active|completed|escalated|cancelled
    initiated_by: Mapped[str] = mapped_column(String(64), default="system")
    escalation_level: Mapped[int] = mapped_column(Integer, default=0)
    version: Mapped[int] = mapped_column(Integer, default=1)
    last_notified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_notification_key: Mapped[str] = mapped_column(String(128), default="")
    initiated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    actions: Mapped[list["PlaybookActionExecution"]] = relationship(back_populates="execution", cascade="all, delete-orphan")
    audit_events: Mapped[list["PlaybookAuditEvent"]] = relationship(back_populates="execution", cascade="all, delete-orphan")


class PlaybookActionExecution(Base):
    __tablename__ = "playbook_action_executions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    execution_id: Mapped[str] = mapped_column(String(36), ForeignKey("playbook_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    step_id: Mapped[str] = mapped_column(String(36), ForeignKey("playbook_steps.id", ondelete="CASCADE"), nullable=False)
    step_order: Mapped[int] = mapped_column(Integer, nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    instruction: Mapped[str] = mapped_column(Text, default="")
    responsible_role: Mapped[str] = mapped_column(String(32), default="operator")
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(24), default="pending")  # pending|in_progress|completed|blocked|skipped
    assigned_user: Mapped[str] = mapped_column(String(120), default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    acknowledged_by: Mapped[str] = mapped_column(String(64), default="")
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    approval_status: Mapped[str] = mapped_column(String(24), default="not_required")  # not_required|pending|approved|rejected
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    execution: Mapped["PlaybookExecution"] = relationship(back_populates="actions")
    approvals: Mapped[list["PlaybookApproval"]] = relationship(back_populates="action_execution", cascade="all, delete-orphan")


class PlaybookApproval(Base):
    __tablename__ = "playbook_approvals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    action_execution_id: Mapped[str] = mapped_column(String(36), ForeignKey("playbook_action_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    execution_id: Mapped[str] = mapped_column(String(36), ForeignKey("playbook_executions.id", ondelete="CASCADE"), nullable=False, index=True)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)  # approved|rejected
    decided_by: Mapped[str] = mapped_column(String(64), nullable=False)
    comment: Mapped[str] = mapped_column(Text, default="")
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    action_execution: Mapped["PlaybookActionExecution"] = relationship(back_populates="approvals")


class PlaybookAuditEvent(Base):
    __tablename__ = "playbook_audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    execution_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("playbook_executions.id", ondelete="CASCADE"), nullable=True, index=True)
    playbook_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("response_playbooks.id", ondelete="SET NULL"), nullable=True, index=True)
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    actor_label: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_role: Mapped[str] = mapped_column(String(32), default="operator")
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    execution: Mapped["PlaybookExecution | None"] = relationship(back_populates="audit_events")


class ResponderTeam(Base):
    __tablename__ = "responder_teams"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    default_skills: Mapped[list] = mapped_column(JSON, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ResponderSkill(Base):
    __tablename__ = "responder_skills"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    category: Mapped[str] = mapped_column(String(32), default="crowd")
    description: Mapped[str] = mapped_column(Text, default="")


class ResponderAvailability(Base):
    __tablename__ = "responder_availability_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    responder_id: Mapped[str] = mapped_column(String(36), ForeignKey("responders.id", ondelete="CASCADE"), nullable=False, index=True)
    previous_status: Mapped[str] = mapped_column(String(24), nullable=False)
    new_status: Mapped[str] = mapped_column(String(24), nullable=False)
    is_override: Mapped[bool] = mapped_column(Boolean, default=False)
    reason: Mapped[str] = mapped_column(Text, default="")
    changed_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ResponderZoneAssignment(Base):
    __tablename__ = "responder_zone_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    responder_id: Mapped[str] = mapped_column(String(36), ForeignKey("responders.id", ondelete="CASCADE"), nullable=False, index=True)
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True)
    zone_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    source: Mapped[str] = mapped_column(String(32), default="manual_checkin")  # manual_checkin|supervisor_assigned|explicit_opt_in
    confidence: Mapped[str] = mapped_column(String(16), default="high")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    assigned_by: Mapped[str] = mapped_column(String(64), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class DispatchAssignment(Base):
    __tablename__ = "dispatch_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_id: Mapped[str] = mapped_column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    responder_id: Mapped[str] = mapped_column(String(36), ForeignKey("responders.id", ondelete="CASCADE"), nullable=False, index=True)
    playbook_execution_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("playbook_executions.id", ondelete="SET NULL"), nullable=True)
    playbook_action_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True, index=True)
    zone_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    responsibility: Mapped[str] = mapped_column(String(160), default="General Incident Response")
    required_role: Mapped[str] = mapped_column(String(32), default="responder")
    required_skills: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(24), default="draft", index=True)
    suitability_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    recommendation_reasons: Mapped[list] = mapped_column(JSON, default=list)
    rejection_reason: Mapped[str] = mapped_column(Text, default="")
    authorized_by: Mapped[str] = mapped_column(String(64), default="")
    created_by: Mapped[str] = mapped_column(String(64), default="system")
    version: Mapped[int] = mapped_column(Integer, default=1)
    dispatched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    arrived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    status_events: Mapped[list["DispatchStatusEvent"]] = relationship(back_populates="assignment", cascade="all, delete-orphan")


class DispatchStatusEvent(Base):
    __tablename__ = "dispatch_status_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    assignment_id: Mapped[str] = mapped_column(String(36), ForeignKey("dispatch_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    from_status: Mapped[str] = mapped_column(String(24), default="")
    to_status: Mapped[str] = mapped_column(String(24), nullable=False)
    actor_label: Mapped[str] = mapped_column(String(64), nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    assignment: Mapped["DispatchAssignment"] = relationship(back_populates="status_events")


class ResponderNotification(Base):
    __tablename__ = "responder_notifications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    assignment_id: Mapped[str] = mapped_column(String(36), ForeignKey("dispatch_assignments.id", ondelete="CASCADE"), nullable=False, index=True)
    responder_id: Mapped[str] = mapped_column(String(36), ForeignKey("responders.id", ondelete="CASCADE"), nullable=False, index=True)
    incident_id: Mapped[str] = mapped_column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False)
    channel: Mapped[str] = mapped_column(String(24), default="in_app")
    dedup_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(24), default="pending")  # pending|sent|dry_run|failed|acknowledged
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DispatchAuditEvent(Base):
    __tablename__ = "dispatch_audit_events"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True)
    incident_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("incidents.id", ondelete="SET NULL"), nullable=True)
    assignment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("dispatch_assignments.id", ondelete="SET NULL"), nullable=True)
    responder_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("responders.id", ondelete="SET NULL"), nullable=True)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    actor_label: Mapped[str] = mapped_column(String(64), nullable=False)
    detail: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ResponderPushSubscription(Base):
    __tablename__ = "responder_push_subscriptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    responder_id: Mapped[str] = mapped_column(String(36), ForeignKey("responders.id", ondelete="CASCADE"), nullable=False, index=True)
    account_username: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    endpoint: Mapped[str] = mapped_column(Text, unique=True, nullable=False)
    p256dh: Mapped[str] = mapped_column(Text, default="")
    auth: Mapped[str] = mapped_column(Text, default="")
    user_agent: Mapped[str] = mapped_column(String(255), default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ResponderCommunication(Base):
    __tablename__ = "responder_communications"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    incident_id: Mapped[str] = mapped_column(String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True)
    assignment_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("dispatch_assignments.id", ondelete="SET NULL"), nullable=True)
    responder_id: Mapped[str] = mapped_column(String(36), ForeignKey("responders.id", ondelete="CASCADE"), nullable=False, index=True)
    comm_type: Mapped[str] = mapped_column(String(32), nullable=False)  # request_assistance|notify_supervisor|report_blocked|operational_note|request_reassignment
    message: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="active")  # active|suspended
    settings: Mapped[dict] = mapped_column(JSON, default=dict)
    created_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class OrganizationMembership(Base):
    __tablename__ = "organization_memberships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    organization_id: Mapped[str] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("admin_account.id", ondelete="CASCADE"), nullable=False, index=True)
    role_code: Mapped[str] = mapped_column(String(48), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class VenueMembership(Base):
    __tablename__ = "venue_memberships"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    venue_id: Mapped[str] = mapped_column(String(36), ForeignKey("venues.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("admin_account.id", ondelete="CASCADE"), nullable=False, index=True)
    role_code: Mapped[str] = mapped_column(String(48), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Role(Base):
    __tablename__ = "rbac_roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(48), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    scope: Mapped[str] = mapped_column(String(24), default="venue")  # platform|organization|venue
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)


class Permission(Base):
    __tablename__ = "rbac_permissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")


class RolePermission(Base):
    __tablename__ = "rbac_role_permissions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    role_code: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    permission_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)


class UserRoleAssignment(Base):
    __tablename__ = "user_role_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(String(36), ForeignKey("admin_account.id", ondelete="CASCADE"), nullable=False, index=True)
    role_code: Mapped[str] = mapped_column(String(48), nullable=False)
    organization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="CASCADE"), nullable=True, index=True)
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="CASCADE"), nullable=True, index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)
    assigned_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class TeamVenueAssignment(Base):
    __tablename__ = "team_venue_assignments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    team_code: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    venue_id: Mapped[str] = mapped_column(String(36), ForeignKey("venues.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_by: Mapped[str] = mapped_column(String(64), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class UserInvitation(Base):
    __tablename__ = "user_invitations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(254), nullable=False, index=True)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    role_code: Mapped[str] = mapped_column(String(48), nullable=False)
    organization_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("organizations.id", ondelete="SET NULL"), nullable=True)
    venue_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("venues.id", ondelete="SET NULL"), nullable=True)
    token_hash: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending")  # pending|accepted|expired|revoked
    invited_by: Mapped[str] = mapped_column(String(64), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
