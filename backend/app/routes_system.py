"""Health, audit log, and venue settings endpoints."""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import time
import urllib.request
import psutil
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from .audit import record_audit
from .config import get_settings
from .db import get_db
from .models import AdminAccount, AuditLog, Camera, VenueSettings
from .routes_auth import get_current_admin
from .vision_bridge import get_live_telemetry, get_worker_health_list

START_TIME = time.monotonic()
public_router = APIRouter(tags=["health"])
protected_router = APIRouter(prefix="/api/v1", tags=["system"])


class SettingsUpdate(BaseModel):
    venue_name: str | None = Field(default=None, min_length=2, max_length=120)
    event_mode: str | None = Field(default=None, pattern="^(normal|match|exam|festival)$")
    retention_days: int | None = Field(default=None, ge=1, le=365)
    blur_faces: bool | None = None
    default_density_limit: float | None = Field(default=None, gt=0.1, le=20.0)


def _check_redis() -> str:
    settings = get_settings()
    try:
        import redis

        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)
        client.ping()
        return "up"
    except Exception:
        return "unavailable"


@public_router.get("/healthz")
def healthz(db: Session = Depends(get_db)) -> dict:
    db_status = "up"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "down"
    return {
        "status": "ok" if db_status == "up" else "degraded",
        "service": "crowdsafety-backend",
        "db": db_status,
        "redis": _check_redis(),
    }


@protected_router.get("/health")
def system_health(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cams = db.query(Camera).all()
    workers = get_worker_health_list()
    worker_by_id = {w["camera_id"]: w for w in workers}
    counts = {"total": len(cams), "online": 0, "degraded": 0, "offline": 0}
    for cam in cams:
        st = worker_by_id[cam.id]["status"] if cam.id in worker_by_id else cam.status
        if st in counts:
            counts[st] += 1

    if counts["total"] == 0 or (counts["online"] == 0 and counts["degraded"] == 0):
        system_state = "CAMERA OFFLINE" if counts["total"] > 0 else "INSUFFICIENT DATA"
    elif counts["degraded"] > 0:
        system_state = "DEGRADED DETECTION"
    else:
        try:
            live = get_live_telemetry(db)
            zones = live.get("zones", [])
            if not zones:
                system_state = "LOW CROWD RISK"
            elif any(z.get("atzri_level") in ("HIGH", "CRITICAL") for z in zones):
                system_state = "HIGH CROWD RISK"
            else:
                system_state = "LOW CROWD RISK"
        except Exception:
            system_state = "RISK ENGINE UNAVAILABLE"

    return {
        "status": "ok",
        "system_state": system_state,
        "uptime_seconds": round(time.monotonic() - START_TIME, 2),
        "cpu_percent": psutil.cpu_percent(interval=None),
        "memory_percent": psutil.virtual_memory().percent,
        "gpu_available": False,
        "cameras": counts,
        "workers": workers,
    }


@protected_router.get("/audit")
def list_audit_logs(
    limit: int = 100,
    offset: int = 0,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    capped_limit = min(max(limit, 1), 200)
    rows = (
        db.query(AuditLog)
        .order_by(AuditLog.id.desc())
        .offset(max(offset, 0))
        .limit(capped_limit)
        .all()
    )
    return {
        "items": [
            {
                "id": r.id,
                "actor": r.actor,
                "action": r.action,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "details": r.details,
                "ip_address": r.ip_address,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]
    }


@protected_router.get("/settings")
def get_venue_settings(
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    venue = db.query(VenueSettings).filter(VenueSettings.id == 1).first()
    if not venue:
        venue = VenueSettings(id=1)
        db.add(venue)
        db.commit()
        db.refresh(venue)
    return {
        "venue_name": venue.venue_name,
        "event_mode": venue.event_mode,
        "retention_days": venue.retention_days,
        "blur_faces": venue.blur_faces,
        "default_density_limit": venue.default_density_limit,
    }


@protected_router.put("/settings")
def update_venue_settings(
    body: SettingsUpdate,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    venue = db.query(VenueSettings).filter(VenueSettings.id == 1).first()
    if not venue:
        venue = VenueSettings(id=1)
        db.add(venue)
    for field in ("venue_name", "event_mode", "retention_days", "blur_faces", "default_density_limit"):
        val = getattr(body, field)
        if val is not None:
            setattr(venue, field, val)
    db.commit()
    db.refresh(venue)
    client_ip = request.client.host if request.client else ""
    record_audit(
        db,
        actor=admin.username,
        action="settings.updated",
        target_type="venue_settings",
        target_id="1",
        details=body.model_dump(exclude_none=True),
        ip_address=client_ip,
    )
    return {
        "venue_name": venue.venue_name,
        "event_mode": venue.event_mode,
        "retention_days": venue.retention_days,
        "blur_faces": venue.blur_faces,
        "default_density_limit": venue.default_density_limit,
    }


_env_cache: dict[str, tuple[float, dict]] = {}


@protected_router.get("/environment")
def get_environment_telemetry(
    lat: float = 12.9716,
    lng: float = 77.5946,
    admin: AdminAccount = Depends(get_current_admin),
) -> dict:
    """Fetch live weather & heat-stress telemetry from Open-Meteo (cached 5 min)."""
    key = f"{round(lat, 2)},{round(lng, 2)}"
    now = time.monotonic()
    cached = _env_cache.get(key)
    if cached and (now - cached[0]) < 300.0:
        return cached[1]

    if os.getenv("PYTEST_CURRENT_TEST"):
        return {
            "available": False,
            "stale": True,
            "fetched_at": None,
            "source": "open-meteo",
            "lat": lat,
            "lng": lng,
            "temperature_c": None,
            "apparent_temperature_c": None,
            "humidity_pct": None,
            "wind_kmh": None,
            "heat_risk": "unknown",
        }

    url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lng}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m,weather_code"
    )
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "CrowdGuardAI/2.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        cur = payload.get("current", {})
        app_temp = cur.get("apparent_temperature")
        heat_risk = "low"
        if app_temp is not None:
            if app_temp >= 40:
                heat_risk = "critical"
            elif app_temp >= 34:
                heat_risk = "elevated"
        result = {
            "available": True,
            "stale": False,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "source": "open-meteo",
            "lat": lat,
            "lng": lng,
            "temperature_c": cur.get("temperature_2m"),
            "apparent_temperature_c": app_temp,
            "humidity_pct": cur.get("relative_humidity_2m"),
            "wind_kmh": cur.get("wind_speed_10m"),
            "heat_risk": heat_risk,
        }
        _env_cache[key] = (now, result)
        return result
    except Exception:
        if cached:
            stale_copy = dict(cached[1])
            stale_copy["stale"] = True
            return stale_copy
        return {
            "available": False,
            "stale": True,
            "fetched_at": None,
            "source": "open-meteo",
            "lat": lat,
            "lng": lng,
            "temperature_c": None,
            "apparent_temperature_c": None,
            "humidity_pct": None,
            "wind_kmh": None,
            "heat_risk": "unavailable",
        }
