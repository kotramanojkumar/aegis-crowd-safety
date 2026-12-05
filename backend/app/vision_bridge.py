"""Manages active CameraStreamWorker instances, geometry/rule sync, alert persistence, and live telemetry."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Iterator

from sqlalchemy.orm import Session

from vision.analytics import AlertRuleConfig, AlertViolation, TripwireConfig, ZoneConfig
from vision.pipeline import CameraStreamWorker, MobileCameraWorker

from . import db as db_mod
from .config import get_settings
from .models import Alert, AlertRule, Camera, Tripwire, Zone

_lock = threading.Lock()
_workers: dict[str, CameraStreamWorker | MobileCameraWorker] = {}
_pipeline_stats = {
    "bus_mode": "in_process_bus",
    "bus_messages": 0,
    "bus_last_error": "",
    "ws_clients": 0,
    "ws_last_pushed_at": "",
    "ws_last_error": "",
}
_pairing_diag = {
    "token_created": False,
    "qr_url": "",
    "phone_page_opened": False,
    "permissions_granted": False,
    "first_frame_received": False,
    "gps_received": False,
    "last_error": "",
}


def update_pairing_diag(**kwargs) -> None:
    with _lock:
        for k, v in kwargs.items():
            if k in _pairing_diag:
                _pairing_diag[k] = v


def get_pairing_diagnostics() -> dict:
    with _lock:
        return dict(_pairing_diag)


def record_ws_client(delta: int) -> None:
    with _lock:
        _pipeline_stats["ws_clients"] = max(0, _pipeline_stats["ws_clients"] + delta)


def record_ws_push(error: str = "") -> None:
    with _lock:
        if error:
            _pipeline_stats["ws_last_error"] = error
        else:
            _pipeline_stats["ws_last_pushed_at"] = datetime.now(timezone.utc).isoformat()
            _pipeline_stats["ws_last_error"] = ""


def ensure_demo_camera_running(db: Session) -> None:
    """Auto-register and start samples/demo.mp4 on startup so live monitoring works out of the box."""
    settings = get_settings()
    if not settings.auto_start_demo:
        return
    from pathlib import Path

    demo_path = Path(settings.demo_video_path)
    if not demo_path.exists():
        return
    cam = db.query(Camera).filter(Camera.source_type == "file").first()
    if not cam:
        cam = Camera(
            name="Demo Entrance (Looping)",
            source_type="file",
            source_uri_enc="plain:" + str(demo_path),
            mount_type="fixed",
            floor_label="Ground Floor",
            status="online",
            last_seen_at=datetime.now(timezone.utc),
        )
        db.add(cam)
        db.commit()
        db.refresh(cam)
    uri = cam.source_uri_enc[6:] if cam.source_uri_enc.startswith("plain:") else str(demo_path)
    start_camera_worker(cam.id, "file", uri, db=db)

    # Also auto-start any other saved non-mobile cameras so streams resume after server restart
    from .security import decrypt_secret

    for saved in db.query(Camera).all():
        if saved.source_type == "mobile" or get_worker(saved.id) is not None:
            continue
        enc = saved.source_uri_enc or ""
        if enc.startswith("plain:"):
            saved_uri = enc[6:]
        elif enc.startswith("enc:"):
            saved_uri = decrypt_secret(enc[4:])
        else:
            saved_uri = enc
        start_camera_worker(saved.id, saved.source_type, saved_uri, db=db)

    from .models import VenueSettings

    venue = db.query(VenueSettings).filter(VenueSettings.id == 1).first()
    retention_days = venue.retention_days if venue else 14
    purge_expired_snapshots(db, retention_days=retention_days)


def purge_expired_snapshots(db: Session, retention_days: int = 14) -> int:
    """Delete occupancy snapshots older than retention_days."""
    from .models import OccupancySnapshot

    cutoff = datetime.now(timezone.utc) - timedelta(days=max(1, retention_days))
    deleted = db.query(OccupancySnapshot).filter(OccupancySnapshot.captured_at < cutoff).delete()
    if deleted:
        db.commit()
    return int(deleted)


def get_worker_health_list() -> list[dict]:
    """Return live metrics for every active camera stream worker."""
    with _lock:
        snapshot = dict(_workers)
    items: list[dict] = []
    for cam_id, w in snapshot.items():
        m = w.metrics
        items.append(
            {
                "camera_id": cam_id,
                "status": m.status,
                "fps": round(float(m.fps), 2),
                "latency_ms": round(float(m.inference_ms), 2),
                "tracks_count": int(m.tracks_count),
                "dropped_frames": int(getattr(m, "dropped_frames", 0)),
                "blur_score": float(getattr(m, "blur_score", 0.0)),
                "last_error": m.last_error or "",
                "last_frame_ts": float(getattr(m, "last_frame_ts", 0.0)),
            }
        )
    return items


def get_pipeline_debug_status(db: Session) -> dict:
    cams = db.query(Camera).all()
    with _lock:
        snapshot = dict(_workers)
        stats = dict(_pipeline_stats)

    video_ok = False
    video_detail = "No camera worker started"
    video_err = ""
    det_ok = False
    det_count = 0
    det_boxes: list[dict] = []
    det_err = ""
    measured_fps = 0.0
    measured_latency_ms = 0.0

    for cam in cams:
        w = snapshot.get(cam.id)
        if w is not None:
            if w.metrics.status == "online":
                video_ok = True
                measured_fps = w.metrics.fps
                measured_latency_ms = w.metrics.inference_ms
                video_detail = f"{cam.name} ({cam.source_type}) streaming at {w.metrics.fps} fps"
            elif w.metrics.last_error:
                video_err = w.metrics.last_error
            if w.metrics.tracks_count > 0 or w.metrics.inference_ms > 0:
                det_ok = w.metrics.tracks_count > 0
                det_count += w.metrics.tracks_count
                det_boxes = [
                    {"track_id": p.track_id, "bbox": list(p.bbox), "confidence": round(p.confidence, 2)}
                    for p in w.metrics.tracks
                ]
            if not det_ok and not det_err:
                det_err = "Waiting for person detections on current frame"

    # Check Redis connectivity (optional in local mode; falls back to in-process bus)
    redis_ok = True
    redis_mode = "in_process_bus"
    redis_err = ""
    try:
        import redis

        rc = redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=0.3, socket_timeout=0.3)
        rc.ping()
        redis_mode = "redis"
    except Exception as exc:
        redis_mode = "in_process_bus"
        redis_err = f"Redis not running locally ({exc.__class__.__name__}); using in-process event bus"

    usb_cams = [c for c in cams if c.source_type == "webcam"]
    usb_err = next((snapshot[c.id].metrics.last_error for c in usb_cams if c.id in snapshot and snapshot[c.id].metrics.last_error), "")
    usb_ok = any(c.id in snapshot and snapshot[c.id].metrics.status == "online" for c in usb_cams)

    return {
        "video_opened": {"ok": video_ok, "detail": video_detail, "last_error": video_err},
        "detections": {
            "ok": det_ok,
            "count": det_count,
            "fps": measured_fps,
            "latency_ms": measured_latency_ms,
            "boxes": det_boxes,
            "last_error": det_err,
        },
        "redis": {
            "ok": redis_ok,
            "mode": redis_mode,
            "messages": stats["bus_messages"],
            "last_error": redis_err,
        },
        "websocket": {
            "ok": stats["ws_clients"] > 0 or bool(stats["ws_last_pushed_at"]),
            "active_clients": stats["ws_clients"],
            "last_pushed_at": stats["ws_last_pushed_at"],
            "last_error": stats["ws_last_error"],
        },
        "usb_camera": {
            "ok": usb_ok,
            "configured": len(usb_cams),
            "last_error": usb_err or ("No USB camera added yet" if not usb_cams else ""),
        },
        "pairing_diagnostics": get_pairing_diagnostics(),
    }


def _on_vision_alert(camera_id: str, violation: AlertViolation, snap_key: str, clip_key: str) -> None:
    db = db_mod.SessionLocal()
    try:
        # Episode grouping: update active open/escalated alert instead of flooding duplicates
        existing = (
            db.query(Alert)
            .filter(
                Alert.camera_id == camera_id,
                Alert.zone_id == violation.zone_id,
                Alert.alert_type == violation.alert_type,
                Alert.status.in_(["open", "escalated"]),
            )
            .first()
        )
        if existing is not None:
            existing.measured_value = max(existing.measured_value, violation.measured_value)
            existing.explanation = violation.explanation
            if snap_key:
                existing.snapshot_key = snap_key
            if clip_key:
                existing.clip_key = clip_key
            db.commit()
            return

        alert = Alert(
            rule_id=violation.rule_id,
            camera_id=camera_id,
            zone_id=violation.zone_id,
            alert_type=violation.alert_type,
            severity=violation.severity,
            status="open",
            explanation=violation.explanation,
            measured_value=violation.measured_value,
            threshold_value=violation.threshold_value,
            snapshot_key=snap_key,
            clip_key=clip_key,
        )
        db.add(alert)
        db.flush()

        # Automatically create or correlate an incident for qualifying high-risk alerts
        qualifying_types = {"restricted", "danger", "exit_congestion", "fall", "fight", "fire_smoke"}
        if alert.severity == "critical" or alert.alert_type in qualifying_types:
            from .routes_incidents import create_or_correlate_incident_from_alert

            create_or_correlate_incident_from_alert(
                db,
                alert,
                actor="vision",
                contributing_factors=[
                    f"alert:{alert.alert_type}",
                    f"measured:{round(float(alert.measured_value or 0.0), 2)}",
                    f"threshold:{round(float(alert.threshold_value or 0.0), 2)}",
                ],
                signal_confidence=0.85,
                signal_freshness="live",
            )
        db.commit()
    finally:
        db.close()


def start_camera_worker(camera_id: str, source_type: str, source_uri: str, db: Session | None = None) -> CameraStreamWorker:
    media_dir = get_settings().media_dir
    with _lock:
        existing = _workers.get(camera_id)
        if existing is not None:
            if existing.source_type == source_type and existing.source_uri == source_uri:
                existing.start()
                worker = existing
            else:
                existing.stop()
                worker = CameraStreamWorker(
                    camera_id=camera_id,
                    source_type=source_type,
                    source_uri=source_uri,
                    media_dir=media_dir,
                    on_alert=_on_vision_alert,
                )
                _workers[camera_id] = worker
                worker.start()
        else:
            worker = CameraStreamWorker(
                camera_id=camera_id,
                source_type=source_type,
                source_uri=source_uri,
                media_dir=media_dir,
                on_alert=_on_vision_alert,
            )
            _workers[camera_id] = worker
            worker.start()
    if db is not None:
        sync_camera_geometry(camera_id, db)
    return worker


def sync_camera_geometry(camera_id: str, db: Session) -> None:
    worker = get_worker(camera_id)
    if worker is None:
        return
    db_zones = db.query(Zone).filter(Zone.camera_id == camera_id).all()
    zone_ids = [z.id for z in db_zones]
    zones = [
        ZoneConfig(
            id=z.id,
            name=z.name,
            zone_type=z.zone_type,
            polygon_norm=z.polygon_norm,
            area_sqm=z.area_sqm,
            max_occupancy=z.max_occupancy,
            density_limit=z.density_limit,
            dwell_limit_sec=z.dwell_limit_sec,
            is_calibrated=z.is_calibrated,
            active=z.active,
        )
        for z in db_zones
    ]
    tripwires = [
        TripwireConfig(
            id=tw.id,
            name=tw.name,
            line_norm=tw.line_norm,
            direction_vec=tw.direction_vec,
            active=tw.active,
        )
        for tw in db.query(Tripwire).filter(Tripwire.camera_id == camera_id).all()
    ]
    rules = []
    if zone_ids:
        for r in db.query(AlertRule).filter(AlertRule.zone_id.in_(zone_ids)).all():
            rules.append(
                AlertRuleConfig(
                    id=r.id,
                    zone_id=r.zone_id,
                    rule_type=r.rule_type,
                    severity=r.severity,
                    cooldown_sec=r.cooldown_sec,
                    muted=r.muted,
                    params=r.params or {},
                )
            )
    worker.update_geometry(zones, tripwires, rules)


def escalate_stale_alerts(db: Session) -> int:
    """Escalate open alerts that remain unacknowledged past rule.escalate_after_sec."""
    now = datetime.now(timezone.utc)
    open_alerts = db.query(Alert).filter(Alert.status == "open", Alert.rule_id.isnot(None)).all()
    escalated = 0
    for alert in open_alerts:
        rule = db.query(AlertRule).filter(AlertRule.id == alert.rule_id).first()
        if not rule or rule.escalate_after_sec <= 0:
            continue
        created = alert.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        if now - created >= timedelta(seconds=rule.escalate_after_sec):
            alert.status = "escalated"
            escalated += 1
    if escalated:
        db.commit()
    return escalated


def start_mobile_worker(camera_id: str, db: Session | None = None) -> MobileCameraWorker:
    media_dir = get_settings().media_dir
    with _lock:
        existing = _workers.get(camera_id)
        if isinstance(existing, MobileCameraWorker):
            existing.start()
            worker = existing
        else:
            if existing is not None:
                existing.stop()
            worker = MobileCameraWorker(camera_id=camera_id, media_dir=media_dir, on_alert=_on_vision_alert)
            _workers[camera_id] = worker
            worker.start()
    if db is not None:
        sync_camera_geometry(camera_id, db)
    return worker


def stop_camera_worker(camera_id: str) -> None:
    with _lock:
        worker = _workers.pop(camera_id, None)
    if worker is not None:
        worker.stop()


def restart_camera_worker(db: Session, camera_id: str) -> bool:
    cam = db.query(Camera).filter(Camera.id == camera_id).first()
    if not cam:
        return False
    stop_camera_worker(camera_id)
    if cam.source_type == "mobile":
        start_mobile_worker(cam.id, db=db)
    else:
        from .security import decrypt_secret

        uri = decrypt_secret(cam.source_uri_enc) if cam.source_uri_enc else ""
        start_camera_worker(cam.id, cam.source_type, uri, db=db)
    return True


def stop_all_workers() -> None:
    with _lock:
        workers = list(_workers.values())
        _workers.clear()
    for w in workers:
        w.stop()


def get_worker(camera_id: str) -> CameraStreamWorker | None:
    with _lock:
        return _workers.get(camera_id)


def get_live_telemetry(db: Session) -> dict:
    escalate_stale_alerts(db)
    cams = db.query(Camera).all()
    with _lock:
        snapshot = dict(_workers)

    cam_items = []
    zone_items = []
    tripwire_items = []
    total_occupancy = 0
    total_entries = 0
    total_exits = 0

    for cam in cams:
        w = snapshot.get(cam.id)
        tracks_count = w.metrics.tracks_count if w else 0
        total_occupancy += tracks_count
        if w and w.metrics.status == "online":
            with _lock:
                _pipeline_stats["bus_messages"] += 1
        cam_items.append(
            {
                "camera_id": cam.id,
                "name": cam.name,
                "status": w.metrics.status if w else cam.status,
                "fps": w.metrics.fps if w else 0.0,
                "inference_ms": w.metrics.inference_ms if w else 0.0,
                "tracks_count": tracks_count,
                "tracks": [
                    {"track_id": p.track_id, "bbox": list(p.bbox), "confidence": round(p.confidence, 2)}
                    for p in (w.metrics.tracks if w else [])
                ],
            }
        )
        if w:
            for zm in w.metrics.zones:
                zone_items.append(
                    {
                        "camera_id": cam.id,
                        "zone_id": zm.zone_id,
                        "name": zm.name,
                        "zone_type": zm.zone_type,
                        "occupancy": zm.occupancy,
                        "density_sqm": zm.density_sqm,
                        "avg_speed": zm.avg_speed,
                        "max_dwell_sec": zm.max_dwell_sec,
                        "is_calibrated": zm.is_calibrated,
                        "risk_level": zm.risk_level,
                        "motion_magnitude": zm.motion_magnitude,
                        "flow_inconsistency": zm.flow_inconsistency,
                        "dominant_flow_deg": getattr(zm, "dominant_flow_deg", 0.0),
                        "flow_coherence": getattr(zm, "flow_coherence", 1.0),
                        "counterflow_ratio": getattr(zm, "counterflow_ratio", 0.0),
                        "counterflow_detected": bool(getattr(zm, "counterflow_detected", False)),
                        "zone_entries": int(getattr(zm, "zone_entries", 0)),
                        "zone_exits": int(getattr(zm, "zone_exits", 0)),
                        "net_flow": int(getattr(zm, "net_flow", 0)),
                        "persistent_congestion": bool(getattr(zm, "persistent_congestion", False)),
                        "bottleneck_detected": bool(getattr(zm, "bottleneck_detected", False)),
                        "stationary_accumulation": bool(getattr(zm, "stationary_accumulation", False)),
                        "flow_confidence": float(getattr(zm, "flow_confidence", 1.0)),
                        "atzri_score": zm.atzri_score,
                        "atzri_level": zm.atzri_level,
                        "atzri_trend": zm.atzri_trend,
                        "atzri_reasons": zm.atzri_reasons,
                        "atzri_components": zm.atzri_components,
                        "camera_score": getattr(zm, "camera_score", zm.atzri_score),
                        "env_contribution": getattr(zm, "env_contribution", 0.0),
                        "env_status": getattr(zm, "env_status", "missing"),
                        "env_quality": getattr(zm, "env_quality", 0.0),
                        "env_source": getattr(zm, "env_source", "open-meteo"),
                        "env_timestamp": getattr(zm, "env_timestamp", None),
                        "reliability": zm.reliability,
                    }
                )
            for tm in w.metrics.tripwires:
                total_entries += tm.entries
                total_exits += tm.exits
                tripwire_items.append(
                    {
                        "camera_id": cam.id,
                        "tripwire_id": tm.tripwire_id,
                        "name": tm.name,
                        "entries": tm.entries,
                        "exits": tm.exits,
                    }
                )

    open_alerts = db.query(Alert).filter(Alert.status.in_(["open", "escalated"])).count()
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "venue": {
            "total_occupancy": total_occupancy,
            "total_entries": total_entries,
            "total_exits": total_exits,
            "cameras_online": sum(1 for c in cam_items if c["status"] == "online"),
            "cameras_total": len(cam_items),
            "active_alerts": open_alerts,
        },
        "cameras": cam_items,
        "zones": zone_items,
        "tripwires": tripwire_items,
    }


def mjpeg_frames(
    worker: CameraStreamWorker,
    *,
    show_boxes: bool = True,
    blur_faces: bool = False,
    show_zones: bool = True,
) -> Iterator[bytes]:
    boundary = b"--frame\r\nContent-Type: image/jpeg\r\n\r\n"
    while True:
        jpeg = worker.get_jpeg(show_boxes=show_boxes, blur_faces=blur_faces, show_zones=show_zones)
        if jpeg is not None:
            yield boundary + jpeg + b"\r\n"
        time.sleep(0.066)
