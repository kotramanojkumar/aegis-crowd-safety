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

from vision.atzri import EnvironmentSignal, compute_heat_index_c

from .audit import record_audit
from .cache import get_cache
from .config import get_settings
from .db import get_db
from .job_queue import get_job_queue
from .models import AdminAccount, AuditLog, Camera, CameraGroup, VenueSettings
from .observability import get_observability
from .rbac import assert_camera_access, require_permission, resolve_scoped_camera_ids
from .routes_auth import get_current_admin
from .security_hardening import get_security_monitor
from .vision_bridge import get_live_telemetry, get_pipeline_debug_status, get_worker_health_list, restart_camera_worker
from vision.ai_orchestrator import get_model_registry
from vision.scheduler import get_scheduler

START_TIME = time.monotonic()
public_router = APIRouter(tags=["health"])
protected_router = APIRouter(prefix="/api/v1", tags=["system"])


class SettingsUpdate(BaseModel):
    venue_name: str | None = Field(default=None, min_length=2, max_length=120)
    event_mode: str | None = Field(default=None, pattern="^(normal|match|exam|festival)$")
    retention_days: int | None = Field(default=None, ge=1, le=365)
    blur_faces: bool | None = None
    default_density_limit: float | None = Field(default=None, gt=0.1, le=20.0)


_redis_probe_cache: dict[str, object] = {"ts": 0.0, "status": "unavailable"}
_gpu_probe_cache: bool | None = None


def _check_redis(*, ttl_sec: float = 15.0) -> str:
    now = time.monotonic()
    cached_ts = float(_redis_probe_cache.get("ts", 0.0) or 0.0)
    if cached_ts > 0 and (now - cached_ts) < ttl_sec:
        return str(_redis_probe_cache.get("status", "unavailable"))
    settings = get_settings()
    try:
        import redis

        client = redis.Redis.from_url(settings.redis_url, socket_connect_timeout=0.05, socket_timeout=0.05)
        client.ping()
        status_val = "up"
    except Exception:
        status_val = "unavailable"
    _redis_probe_cache["ts"] = now
    _redis_probe_cache["status"] = status_val
    return status_val


def _check_gpu_available() -> bool:
    global _gpu_probe_cache
    if _gpu_probe_cache is not None:
        return _gpu_probe_cache
    import shutil
    import sys

    torch_mod = sys.modules.get("torch")
    if torch_mod is not None:
        try:
            _gpu_probe_cache = bool(torch_mod.cuda.is_available())
        except Exception:
            _gpu_probe_cache = False
        return _gpu_probe_cache
    _gpu_probe_cache = os.path.exists("/dev/nvidia0") or shutil.which("nvidia-smi") is not None
    return _gpu_probe_cache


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
    venue_id: str | None = None,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam_ids = resolve_scoped_camera_ids(db, admin, venue_id)
    cam_q = db.query(Camera)
    if cam_ids is not None:
        cam_q = cam_q.filter(Camera.id.in_(cam_ids)) if cam_ids else cam_q.filter(False)
    cams = cam_q.all()
    workers = [w for w in get_worker_health_list() if cam_ids is None or w["camera_id"] in cam_ids]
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
            live = get_live_telemetry(db, camera_ids=cam_ids)
            zones = live.get("zones", [])
            if not zones:
                system_state = "LOW CROWD RISK"
            elif any(z.get("atzri_level") in ("HIGH", "CRITICAL") for z in zones):
                system_state = "HIGH CROWD RISK"
            else:
                system_state = "LOW CROWD RISK"
        except Exception:
            system_state = "RISK ENGINE UNAVAILABLE"

    db_status = "up"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        db_status = "down"

    pipe_diag = get_pipeline_debug_status(db)
    ws_diag = pipe_diag.get("websocket", {})
    return {
        "status": "ok" if db_status == "up" else "degraded",
        "system_state": system_state,
        "uptime_seconds": round(time.monotonic() - START_TIME, 2),
        "cpu_percent": psutil.cpu_percent(interval=None),
        "memory_percent": psutil.virtual_memory().percent,
        "gpu_available": _check_gpu_available(),
        "cameras": counts,
        "workers": workers,
        "api_metrics": get_observability().summary(),
        "security_monitor": get_security_monitor().summary(),
        "cache": get_cache().stats(),
        "job_queue": get_job_queue().stats(),
        "ai_models": get_model_registry().summary(),
        "scheduler": get_scheduler().summary(),
        "websocket": {
            "active_clients": ws_diag.get("active_clients", 0),
            "last_pushed_at": ws_diag.get("last_pushed_at", ""),
            "last_error": ws_diag.get("last_error", ""),
        },
        "db": db_status,
    }


@protected_router.post("/workers/{camera_id}/restart")
def controlled_worker_restart(
    camera_id: str,
    request: Request,
    admin: AdminAccount = Depends(get_current_admin),
    db: Session = Depends(get_db),
) -> dict:
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Camera not found")
    assert_camera_access(db, admin, camera_id)
    venue_id = None
    if cam.group_id:
        grp = db.query(CameraGroup).filter(CameraGroup.id == cam.group_id).first()
        venue_id = grp.venue_id if grp else None
    require_permission(db, admin, "cameras.manage", venue_id=venue_id)
    ok = restart_camera_worker(db, camera_id)
    if not ok:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Camera not found")
    record_audit(db, actor=admin.username, action="worker.restarted", target_type="camera", target_id=camera_id, ip_address=request.client.host if request.client else "")
    return {"camera_id": camera_id, "restarted": True}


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


def get_latest_environment_signal() -> EnvironmentSignal:
    """Return the latest cached EnvironmentSignal without blocking vision workers."""
    if not _env_cache:
        return EnvironmentSignal(available=False, stale=True, quality=0.0)
    latest_ts, payload = max(_env_cache.values(), key=lambda x: x[0])
    is_stale = bool(payload.get("stale", False)) or ((time.monotonic() - latest_ts) >= 300.0)
    return EnvironmentSignal(
        available=bool(payload.get("available", False)),
        stale=is_stale,
        source=str(payload.get("source", "open-meteo")),
        fetched_at=payload.get("fetched_at"),
        temperature_c=payload.get("temperature_c"),
        apparent_temperature_c=payload.get("apparent_temperature_c"),
        humidity_pct=payload.get("humidity_pct"),
        heat_index_c=payload.get("heat_index_c"),
        us_aqi=payload.get("us_aqi"),
        weather_code=payload.get("weather_code"),
        severe_weather=bool(payload.get("severe_weather", False)),
        quality=0.4 if is_stale else float(payload.get("quality", 0.0)),
    )


@protected_router.get("/environment")
def get_environment_telemetry(
    lat: float = 12.9716,
    lng: float = 77.5946,
    admin: AdminAccount = Depends(get_current_admin),
) -> dict:
    """Fetch live weather, heat index & AQI telemetry from Open-Meteo (cached 5 min)."""
    key = f"{round(lat, 2)},{round(lng, 2)}"
    now = time.monotonic()
    cached = _env_cache.get(key)
    if cached and (now - cached[0]) < 300.0:
        return cached[1]

    if os.getenv("PYTEST_CURRENT_TEST"):
        return {
            "available": False,
            "stale": True,
            "quality": 0.0,
            "fetched_at": None,
            "source": "open-meteo",
            "lat": lat,
            "lng": lng,
            "temperature_c": None,
            "apparent_temperature_c": None,
            "heat_index_c": None,
            "humidity_pct": None,
            "wind_kmh": None,
            "us_aqi": None,
            "weather_code": None,
            "severe_weather": False,
            "heat_risk": "unknown",
        }

    weather_url = (
        f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lng}"
        "&current=temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m,weather_code"
    )
    aqi_url = (
        f"https://air-quality-api.open-meteo.com/v1/air-quality?latitude={lat}&longitude={lng}"
        "&current=us_aqi"
    )
    try:
        req = urllib.request.Request(weather_url, headers={"User-Agent": "CrowdGuardAI/2.0"})
        with urllib.request.urlopen(req, timeout=4) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        cur = payload.get("current", {})
        temp_c = cur.get("temperature_2m")
        hum_pct = cur.get("relative_humidity_2m")
        app_temp = cur.get("apparent_temperature")
        hi_c = compute_heat_index_c(temp_c, hum_pct)
        w_code = cur.get("weather_code")
        severe = bool(w_code is not None and int(w_code) >= 95)

        us_aqi = None
        try:
            aqi_req = urllib.request.Request(aqi_url, headers={"User-Agent": "CrowdGuardAI/2.0"})
            with urllib.request.urlopen(aqi_req, timeout=3) as aresp:
                apayload = json.loads(aresp.read().decode("utf-8"))
                us_aqi = apayload.get("current", {}).get("us_aqi")
        except Exception:
            us_aqi = None

        heat_risk = "low"
        peak_heat = max([v for v in (app_temp, hi_c) if v is not None], default=None)
        if peak_heat is not None:
            if peak_heat >= 40:
                heat_risk = "critical"
            elif peak_heat >= 34:
                heat_risk = "elevated"

        quality = 1.0 if us_aqi is not None else 0.7
        result = {
            "available": True,
            "stale": False,
            "quality": quality,
            "fetched_at": datetime.now(timezone.utc).isoformat(),
            "source": "open-meteo",
            "lat": lat,
            "lng": lng,
            "temperature_c": temp_c,
            "apparent_temperature_c": app_temp,
            "heat_index_c": hi_c,
            "humidity_pct": hum_pct,
            "wind_kmh": cur.get("wind_speed_10m"),
            "us_aqi": us_aqi,
            "weather_code": w_code,
            "severe_weather": severe,
            "heat_risk": heat_risk,
        }
        _env_cache[key] = (now, result)
        return result
    except Exception:
        if cached:
            stale_copy = dict(cached[1])
            stale_copy["stale"] = True
            stale_copy["quality"] = 0.4
            return stale_copy
        return {
            "available": False,
            "stale": True,
            "quality": 0.0,
            "fetched_at": None,
            "source": "open-meteo",
            "lat": lat,
            "lng": lng,
            "temperature_c": None,
            "apparent_temperature_c": None,
            "heat_index_c": None,
            "humidity_pct": None,
            "wind_kmh": None,
            "us_aqi": None,
            "weather_code": None,
            "severe_weather": False,
            "heat_risk": "unavailable",
        }
