"""Audit logging helper for all administrator actions."""
from __future__ import annotations

from sqlalchemy.orm import Session
from .models import AuditLog


def record_audit(
    db: Session,
    *,
    actor: str,
    action: str,
    target_type: str = "system",
    target_id: str = "",
    details: dict | None = None,
    ip_address: str = "",
) -> AuditLog:
    entry = AuditLog(
        actor=actor,
        action=action,
        target_type=target_type,
        target_id=target_id,
        details=details or {},
        ip_address=ip_address,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry
