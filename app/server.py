"""Aegis local-first HTTP service. Run with: python -m app.server"""
from __future__ import annotations

import base64
import csv
import hashlib
import hmac
import io
import ipaddress
import json
import math
import os
import secrets
import socket
import ssl
import threading
import time
from datetime import datetime, timezone
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit, urlunsplit

from .risk import assess_zone
from .store import Store, utc_now
from .vision import CameraManager, VisionUnavailable, vision_ready

ROOT = Path(__file__).resolve().parent.parent
STATIC = ROOT / "web"
MODE = os.getenv("AEGIS_MODE", "live").lower()
if MODE not in ("demo", "live"):
    raise RuntimeError("AEGIS_MODE must be 'demo' or 'live'.")
DB_PATH = os.getenv("AEGIS_DB", str(ROOT / "data" / "aegis.sqlite3"))
HOST = os.getenv("AEGIS_HOST", "127.0.0.1")
PORT = int(os.getenv("AEGIS_PORT", "8765"))
REAL_CAMERA_SOURCES = {"rtsp", "webcam", "mobile"}
DEMO_ZONE_IDS = {"z-plaza", "z-queue", "z-platform", "z-restrict"}
SESSION_KEY = os.getenv("AEGIS_SECRET_KEY", secrets.token_bytes(32).hex()).encode()
STORE = Store(DB_PATH)
if MODE == "live":
    RESTORE_CAMERA_ROWS = STORE.rows("SELECT * FROM cameras WHERE source IN ('rtsp','webcam') AND status IN ('online','degraded','connecting')")
    # Never carry an "online" badge across a process restart without a fresh frame.
    STORE.execute("UPDATE cameras SET status='offline' WHERE source IN ('rtsp','webcam') AND status IN ('online','connecting','degraded')")
    STORE.execute("UPDATE cameras SET status='offline',source_label='PHONE CAMERA · OFFLINE' WHERE source='mobile' AND status!='offline'")
else:
    RESTORE_CAMERA_ROWS = []
LAST_DEMO_SAMPLE = 0.0
SIMULATION_LOCK = threading.Lock()
LIVE_LOCK = threading.RLock()
LIVE_METRICS: dict[str, dict] = {}
LOGIN_ATTEMPTS: dict[str, list[float]] = {}
LOGIN_LOCK = threading.Lock()
MOBILE_LOCK = threading.RLock()
MOBILE_PAIRS: dict[str, float] = {}
MOBILE_TOKENS: dict[str, dict[str, object]] = {}
MOBILE_GEO_WRITES: dict[str, float] = {}
TLS_CERT = os.getenv("AEGIS_TLS_CERT", "")
TLS_KEY = os.getenv("AEGIS_TLS_KEY", "")
if bool(TLS_CERT) != bool(TLS_KEY):
    raise RuntimeError("Set both AEGIS_TLS_CERT and AEGIS_TLS_KEY to enable HTTPS.")


def _encrypt_auth(value: str) -> str:
    if not value:
        return ""
    try:
        from cryptography.fernet import Fernet
    except Exception as exc:
        raise ValueError("Camera credentials require cryptography. Install requirements-vision.txt.") from exc
    key = os.getenv("AEGIS_SECRET_KEY", "")
    if not key:
        raise ValueError("Set AEGIS_SECRET_KEY before saving camera credentials.")
    try:
        return Fernet(key.encode()).encrypt(value.encode()).decode()
    except Exception as exc:
        raise ValueError("AEGIS_SECRET_KEY must be a valid Fernet key.") from exc


def _decrypt_auth(value: str) -> str:
    if not value:
        return ""
    from cryptography.fernet import Fernet
    key = os.getenv("AEGIS_SECRET_KEY", "")
    if not key:
        raise ValueError("AEGIS_SECRET_KEY is missing; stored camera credential cannot be decrypted.")
    return Fernet(key.encode()).decrypt(value.encode()).decode()


def _sanitize_uri(value: str) -> tuple[str, str]:
    parsed = urlsplit(value.strip())
    if parsed.scheme.lower() not in ("rtsp", "rtsps") or not parsed.hostname:
        raise ValueError("Enter a valid rtsp:// or rtsps:// camera address.")
    if parsed.query or parsed.fragment:
        raise ValueError("RTSP query strings and fragments are not accepted; put credentials in the credential fields.")
    auth = ""
    if parsed.username is not None or parsed.password is not None:
        auth = f"{unquote(parsed.username or '')}:{unquote(parsed.password or '')}"
    try:
        port = f":{parsed.port}" if parsed.port else ""
    except ValueError as exc:
        raise ValueError("Invalid RTSP port.") from exc
    clean = urlunsplit((parsed.scheme.lower(), parsed.hostname + port, parsed.path, "", ""))
    return clean, auth


def _geo_pair(latitude: object, longitude: object) -> tuple[float | None, float | None]:
    lat_raw, lon_raw = str(latitude or "").strip(), str(longitude or "").strip()
    if not lat_raw and not lon_raw:
        return None, None
    if not lat_raw or not lon_raw:
        raise ValueError("Enter both latitude and longitude, or leave both blank.")
    try:
        lat, lon = float(lat_raw), float(lon_raw)
    except ValueError as exc:
        raise ValueError("Latitude and longitude must be valid numbers.") from exc
    if not math.isfinite(lat) or not math.isfinite(lon) or not -90 <= lat <= 90 or not -180 <= lon <= 180:
        raise ValueError("Latitude must be -90 to 90 and longitude -180 to 180.")
    return lat, lon


def _camera_polygon(value: object) -> list[list[float]]:
    if value is None or value == "":
        return []
    try:
        if isinstance(value, str):
            points = [[float(part.strip()) for part in pair.split(",")] for pair in value.split(";") if pair.strip()]
        elif isinstance(value, list):
            points = [[float(point[0]), float(point[1])] for point in value]
        else:
            raise ValueError
    except (TypeError, ValueError, IndexError) as exc:
        raise ValueError("Boundary must use x,y pairs separated by semicolons.") from exc
    if not points:
        return []
    if not 3 <= len(points) <= 64 or any(len(point) != 2 or not all(math.isfinite(v) and 0 <= v <= 1 for v in point) for point in points):
        raise ValueError("Camera boundary needs 3–64 points with normalized x and y values between 0 and 1.")
    return [[round(point[0], 6), round(point[1], 6)] for point in points]


def _session_signature(payload: str) -> str:
    return hmac.new(SESSION_KEY, payload.encode(), hashlib.sha256).hexdigest()


def _token_digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _lan_ip() -> str:
    """Choose the interface address used to reach other devices on this LAN."""
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.connect(("8.8.8.8", 80))
        address = probe.getsockname()[0]
        probe.close()
        if not address.startswith("127."):
            return address
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            address = info[4][0]
            if not address.startswith("127."):
                return address
    except OSError:
        pass
    return "127.0.0.1"


def _mobile_base_url(handler: "Handler") -> str:
    secure_transport = bool(TLS_CERT) or os.getenv("AEGIS_HTTPS_TERMINATION", "0") == "1"
    configured = os.getenv("AEGIS_PUBLIC_URL", "").strip().rstrip("/")
    if configured:
        parsed = urlsplit(configured)
        if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("AEGIS_PUBLIC_URL must be a base URL such as https://192.168.1.20:8765.")
        return configured
    scheme = "https" if secure_transport else "http"
    host = urlsplit("//" + handler.headers.get("Host", "")).hostname or ""
    try: routable_host = bool(host) and not ipaddress.ip_address(host).is_loopback
    except ValueError: routable_host = False
    if routable_host:
        host_header = handler.headers.get("Host", "")
        return f"{scheme}://{host_header}"
    return f"{scheme}://{_lan_ip()}:{PORT}"


def _mobile_pair_create(handler: "Handler", actor: str) -> None:
    if MODE != "live":
        handler._json({"error":"Mobile cameras require AEGIS_MODE=live. Demo data is disabled for live monitoring."}, 409)
        return
    ready, message = vision_ready()
    if not ready:
        handler._json({"error":message}, 503)
        return
    pair_token = secrets.token_urlsafe(32)
    with MOBILE_LOCK:
        now = time.time()
        for key, expiry in list(MOBILE_PAIRS.items()):
            if expiry < now: MOBILE_PAIRS.pop(key, None)
        MOBILE_PAIRS[_token_digest(pair_token)] = now + 300
    pair_url = _mobile_base_url(handler) + "/mobile.html#pair=" + quote(pair_token, safe="")
    secure_transport = bool(TLS_CERT) or os.getenv("AEGIS_HTTPS_TERMINATION", "0") == "1"
    if pair_url.startswith("https://") and not secure_transport:
        handler._json({"error":"AEGIS_PUBLIC_URL uses HTTPS, but Aegis has no TLS certificate or HTTPS-termination setting. Configure TLS, then create a fresh pairing code."},400)
        return
    STORE.audit(actor,"mobile.pair.create","phone-camera","Issued a one-use phone pairing QR; the token expires in five minutes.")
    qr_data = ""
    try:
        import qrcode
        import qrcode.image.svg
        image = qrcode.make(pair_url, image_factory=qrcode.image.svg.SvgPathImage)
        buffer = io.BytesIO(); image.save(buffer)
        qr_data = "data:image/svg+xml;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")
    except Exception as exc:
        handler._json({"error":f"QR support is unavailable ({type(exc).__name__}). Install requirements-vision.txt."}, 503)
        return
    handler._json({"pair_url":pair_url, "qr":qr_data, "expires_in_seconds":300,
                   "secure_context":pair_url.startswith("https://") and secure_transport,
                   "lan_reachable":HOST not in ("127.0.0.1","localhost","::1"),
                   "instruction":"Scan using a phone on the same network. Phone camera and GPS access require trusted HTTPS."})


def _verify_session(handler: "Handler") -> str | None:
    cookie = SimpleCookie()
    try:
        cookie.load(handler.headers.get("Cookie", ""))
        value = cookie["aegis_session"].value
        token, signature = value.rsplit(".", 1)
        expected = _session_signature(token)
        if not hmac.compare_digest(signature, expected):
            return None
        decoded = base64.urlsafe_b64decode(token.encode() + b"=" * (-len(token) % 4)).decode()
        username, exp, _nonce = decoded.split("|", 2)
        if int(exp) < int(time.time()) or not STORE.user(username):
            return None
        return username
    except Exception:
        return None


def _csrf_cookie(handler: "Handler") -> str:
    cookie = SimpleCookie()
    try:
        cookie.load(handler.headers.get("Cookie", ""))
        return cookie["aegis_csrf"].value
    except Exception:
        return ""


def _verify_password(username: str, password: str) -> bool:
    user = STORE.user(username)
    if not user:
        return False
    check = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(user["salt"]), 310_000).hex()
    return hmac.compare_digest(check, user["password_hash"])


def _zones() -> list[dict]:
    result = STORE.rows("SELECT * FROM zones ORDER BY name")
    if MODE == "live": result = [z for z in result if z["id"] not in DEMO_ZONE_IDS]
    for z in result:
        z["boundary"] = json.loads(z["boundary"])
        z["safe"] = bool(z["safe"])
    return result


def _cameras() -> list[dict]:
    cameras = STORE.rows("SELECT * FROM cameras ORDER BY name")
    if MODE == "live":
        cameras = [c for c in cameras if c["source"] in REAL_CAMERA_SOURCES]
    for c in cameras:
        c.pop("encrypted_auth", None)
        # Even an RTSP path may contain a vendor token. Only the backend uses it.
        c.pop("uri", None)
        try: c["image_boundary"] = json.loads(c.get("image_boundary") or "[]")
        except (TypeError, ValueError): c["image_boundary"] = []
        if MODE == "demo" and c["source"] == "demo":
            c["status"] = {"cam-05":"offline","cam-06":"degraded"}.get(c["id"], "simulation")
        if c["source"] in REAL_CAMERA_SOURCES:
            with LIVE_LOCK:
                live = LIVE_METRICS.get(c["id"], {})
                c["current_people"] = live.get("people")
                c["current_people_in_boundary"] = live.get("people_in_boundary")
                c["last_inference"] = live.get("last_inference")
                c["video_stale"] = bool(live.get("video_stale", False))
                c["video_problem"] = live.get("video_problem", "")
    return cameras


def _measurements(zones: list[dict]) -> dict[str, dict]:
    if MODE == "demo":
        t = time.time() / 55
        baselines = {"z-plaza": 352, "z-queue": 220, "z-platform": 576, "z-restrict": 4}
        areas = {z["id"]: z["area_m2"] for z in zones}
        values = {}
        for index, z in enumerate(zones):
            zid = z["id"]
            swing = 20 * math.sin(t + index * .9) + 8 * math.sin(t * .37 + index)
            occupancy = max(0, int(baselines.get(zid, 80) + swing))
            flow = 28 + 15 * math.sin(t * .6 + index)
            outflow = 22 + 11 * math.cos(t * .8 + index * .7)
            stagnation = max(0.0, min(.85, .15 + .55 * (math.sin(t * .33 + index * 1.4) > .48)))
            values[zid] = {"occupancy": occupancy, "density": occupancy / max(1.0, areas[zid]),
                           "inflow": round(flow, 1), "outflow": round(outflow, 1),
                           "stagnation": round(stagnation, 2), "source": "simulation"}
        _persist_simulation(values)
        return values
    with LIVE_LOCK:
        cam_stats = {k: dict(v) for k,v in LIVE_METRICS.items()}
    camera_list = _cameras()
    values = {}
    for z in zones:
        matching = [c for c in camera_list if c.get("zone_id") == z["id"] and c["source"] in REAL_CAMERA_SOURCES and c["status"] == "online"]
        if len(matching) == 1 and matching[0].get("image_boundary"):
            zone_people = cam_stats.get(matching[0]["id"], {}).get("people_in_boundary")
            if zone_people is not None:
                occupancy = int(zone_people)
                values[z["id"]] = {"occupancy": occupancy, "density": occupancy / max(1.0,float(z["area_m2"])),
                                   "inflow": None, "outflow": None, "stagnation": None, "source": "camera_model"}
                continue
        values[z["id"]] = {"occupancy": 0, "density": None, "inflow": None, "outflow": None,
                           "stagnation": None, "source": "unavailable"}
    _persist_live_measurements(values)
    return values


def _persist_simulation(values: dict[str, dict]) -> None:
    global LAST_DEMO_SAMPLE
    now = time.time()
    if now - LAST_DEMO_SAMPLE < 3:
        return
    with SIMULATION_LOCK:
        if now - LAST_DEMO_SAMPLE < 3:
            return
        for zid, v in values.items():
            STORE.execute("INSERT INTO snapshots(zone_id,at,occupancy,density,inflow,outflow,stagnation,source) VALUES(?,?,?,?,?,?,?,?)",
                          (zid, utc_now(), v["occupancy"], v["density"], v["inflow"], v["outflow"], v["stagnation"], "simulation"))
        STORE.execute("DELETE FROM snapshots WHERE id NOT IN (SELECT id FROM snapshots ORDER BY id DESC LIMIT 6000)")
        LAST_DEMO_SAMPLE = now


LAST_LIVE_SAMPLE = 0.0


def _persist_live_measurements(values: dict[str, dict]) -> None:
    global LAST_LIVE_SAMPLE
    now = time.time()
    if now - LAST_LIVE_SAMPLE < 5:
        return
    with SIMULATION_LOCK:
        if now - LAST_LIVE_SAMPLE < 5:
            return
        for zid, value in values.items():
            if value["source"] != "camera_model" or value["density"] is None:
                continue
            STORE.execute("INSERT INTO snapshots(zone_id,at,occupancy,density,inflow,outflow,stagnation,source) VALUES(?,?,?,?,?,?,?,?)",
                          (zid,utc_now(),value["occupancy"],value["density"],0,0,0,"camera_model"))
        STORE.execute("DELETE FROM snapshots WHERE id NOT IN (SELECT id FROM snapshots ORDER BY id DESC LIMIT 6000)")
        LAST_LIVE_SAMPLE = now


def build_overview() -> dict:
    zones = _zones()
    measurements = _measurements(zones)
    camera_list = _cameras()
    incident_sql = "SELECT * FROM incidents WHERE status!='resolved'"
    if MODE == "live": incident_sql += " AND source!='simulation'"
    incidents = STORE.rows(incident_sql + " ORDER BY CASE severity WHEN 'critical' THEN 1 WHEN 'high' THEN 2 WHEN 'caution' THEN 3 ELSE 4 END, created_at DESC")
    zone_metrics = []
    for z in zones:
        current = measurements[z["id"]]
        history_source = "simulation" if MODE == "demo" else "camera_model"
        history = STORE.rows("SELECT occupancy, at FROM snapshots WHERE zone_id=? AND source=? ORDER BY id DESC LIMIT 10", (z["id"],history_source))[::-1]
        risk = assess_zone(z, current, history)
        if current["density"] is None:
            risk["density"] = None
            risk["signals"] = [s for s in risk["signals"] if s["key"] != "density"]
        zone_metrics.append({**z, **current, **risk,
                             "cameras": [c["id"] for c in camera_list if c.get("zone_id") == z["id"]]})
    active = sum(c["status"] == "online" for c in camera_list) if MODE == "live" else sum(c["status"] in ("simulation", "online") for c in camera_list)
    offline = sum(c["status"] == "offline" for c in camera_list)
    degraded = sum(c["status"] == "degraded" for c in camera_list)
    if MODE == "live":
        for z in zone_metrics:
            if z["source"] != "camera_model":
                z["level"] = "unavailable"
                z["confidence"] = 0
                z["occupancy"] = None
                z["occupancy_pct"] = None
                z["density"] = None
                z["signals"] = []
                z["actions"] = ["Connect exactly one camera to this zone, configure its image polygon, and validate the count before using occupancy or density."]
                z["source"] = "unavailable"
        # This is the sum of current camera-local tracks. It can double-count
        # people visible to overlapping cameras and is not venue occupancy.
        all_people = sum(int(c["current_people"]) for c in camera_list
                         if c["source"] in REAL_CAMERA_SOURCES and c["status"] == "online"
                         and c.get("current_people") is not None)
        calibrated = [z for z in zone_metrics if z["source"] == "camera_model"]
        safe_people = sum(int(z["occupancy"]) for z in calibrated if z["safe"]) if calibrated else None
        restricted_people = sum(int(z["occupancy"]) for z in calibrated if not z["safe"]) if calibrated else None
        avg_in = avg_out = None
    else:
        safe_people = sum(z["occupancy"] for z in zone_metrics if z["safe"])
        restricted_people = sum(z["occupancy"] for z in zone_metrics if not z["safe"])
        all_people = safe_people + restricted_people
        avg_in = sum(z["inflow"] for z in zone_metrics)
        avg_out = sum(z["outflow"] for z in zone_metrics)
    return {
        "mode": MODE, "source_label": "SIMULATION · TRAINING DATA" if MODE == "demo" else "LIVE CAMERA TRACKS · CROSS-CAMERA OVERLAP MAY DUPLICATE",
        "generated_at": utc_now(),
        "summary": {"people": all_people, "safe_people": safe_people, "restricted_people": restricted_people,
                    "active_cameras": active, "offline_cameras": offline, "degraded_cameras": degraded,
                    "zone_counts": {level: sum(z["level"] == level for z in zone_metrics) for level in ("normal","caution","high","critical")},
                    "active_incidents": sum(i["status"] != "resolved" for i in incidents),
                    "pending_responses": sum(i["status"] == "open" for i in incidents),
                    "inflow_per_min": round(avg_in, 1) if avg_in is not None else None, "outflow_per_min": round(avg_out, 1) if avg_out is not None else None,
                    "peak_occupancy": max((z["occupancy_pct"] or 0 for z in zone_metrics), default=0) if MODE == "demo" else None,
                    "video_latency_ms": None if MODE == "live" else 180,
                    "ai_latency_ms": round(sum((c["latency_ms"] or 0) for c in camera_list if c["status"] == "online") / max(1, sum(c["status"] == "online" for c in camera_list))) if MODE == "live" else 92,
                    "dropped_frames": sum(c["dropped_frames"] for c in camera_list)},
        "zones": zone_metrics, "cameras": camera_list,
        "incidents": [{k:i[k] for k in ("id","category","severity","title","location","camera_id","zone_id","confidence","status","source","created_at","assignee")} for i in incidents[:12]],
    }


def camera_update(camera_id: str, **fields: object) -> None:
    allowed = {"status", "fps", "latency_ms", "dropped_frames", "last_seen", "resolution"}
    updates = {k:v for k,v in fields.items() if k in allowed}
    if fields.get("inference_ms") is not None: updates["latency_ms"] = int(fields["inference_ms"])
    if fields.get("dropped_frames") is not None: updates["dropped_frames"] = int(fields["dropped_frames"])
    if camera_id.startswith("phone-") and fields.get("status"):
        updates["source_label"] = {"online":"PHONE CAMERA · LIVE", "offline":"PHONE CAMERA · OFFLINE", "degraded":"PHONE CAMERA · CHECK FEED"}.get(str(fields["status"]),"PHONE CAMERA")
    if "status" in updates and updates["status"] == "online":
        updates["last_seen"] = utc_now()
    with LIVE_LOCK:
        LIVE_METRICS.setdefault(camera_id, {}).update({k:v for k,v in fields.items() if k not in ("status", "error")})
    if updates:
        sets = ",".join(f"{k}=?" for k in updates)
        STORE.execute(f"UPDATE cameras SET {sets} WHERE id=?", (*updates.values(), camera_id))
    candidates = fields.get("possible_falls")
    if candidates:
        camera = STORE.one("SELECT name,location,zone_id FROM cameras WHERE id=?", (camera_id,)) or {}
        existing = STORE.one("SELECT id FROM incidents WHERE camera_id=? AND category='fall' AND source='camera_model' AND status!='resolved' LIMIT 1",(camera_id,))
        if not existing:
            now=utc_now(); track=candidates[0]
            incident_id="OBS-"+datetime.now(timezone.utc).strftime("%y%m%d%H%M")+"-"+secrets.token_hex(2).upper()
            note=f"Unverified visual cue: track #{track['track_id']} had a low, wide posture and little movement for at least {track['duration_seconds']} seconds. This heuristic can be wrong and is not a medical diagnosis."
            STORE.execute("INSERT INTO incidents(id,category,severity,title,location,camera_id,zone_id,confidence,status,source,created_at,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                          (incident_id,"fall","high","Possible fall-like posture — verify live video",camera.get("location") or camera.get("name") or "Camera location unset",camera_id,camera.get("zone_id"),.5,"open","camera_model",now,json.dumps([{"at":now,"actor":"camera heuristic","text":note}])) )


CAMERA_MANAGER = CameraManager(camera_update)


def _restore_live_cameras() -> None:
    """Reconnect previously active host and RTSP cameras after a service restart."""
    for camera in RESTORE_CAMERA_ROWS:
        try:
            camera["image_boundary"] = json.loads(camera.get("image_boundary") or "[]")
            uri = camera.get("uri") or ""
            if camera["source"] == "rtsp":
                auth = _decrypt_auth(camera.get("encrypted_auth") or "")
                if auth:
                    username,password = auth.split(":",1) if ":" in auth else (auth,"")
                    parsed=urlsplit(uri)
                    uri=urlunsplit((parsed.scheme,f"{quote(username,safe='')}:{quote(password,safe='')}@{parsed.netloc}",parsed.path,"",""))
            CAMERA_MANAGER.start(camera, uri)
        except Exception as exc:
            print(f"Could not restore camera {camera.get('id','unknown')}: {type(exc).__name__}")


class Handler(BaseHTTPRequestHandler):
    server_version = "Aegis/0.1"
    sys_version = ""

    def log_message(self, fmt: str, *args: object) -> None:
        # Avoid logging paths/queries that could contain camera endpoint data.
        print(f"{self.log_date_time_string()} {self.command} {self.path.split('?')[0]} {args[1] if len(args)>1 else ''}")

    def _headers(self, content_type: str = "application/json; charset=utf-8", length: int | None = None) -> None:
        self.send_header("Content-Type", content_type)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(self), geolocation=(self), microphone=()")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")
        self.send_header("Cache-Control", "no-store")
        if length is not None:
            self.send_header("Content-Length", str(length))

    def _json(self, value: object, status: int = 200) -> None:
        raw = json.dumps(value, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()
        self.send_response(status)
        self._headers(length=len(raw))
        self.end_headers()
        self.wfile.write(raw)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length > 64_000:
            raise ValueError("Request body is too large.")
        raw = self.rfile.read(length)
        if not raw:
            return {}
        obj = json.loads(raw)
        if not isinstance(obj, dict):
            raise ValueError("Expected a JSON object.")
        return obj

    def _actor(self, write: bool = False) -> str | None:
        actor = _verify_session(self)
        if not actor:
            self._json({"error":"Authentication required."}, 401)
            return None
        if write and (not _csrf_cookie(self) or not hmac.compare_digest(_csrf_cookie(self), self.headers.get("X-Aegis-CSRF", ""))):
            self._json({"error":"CSRF check failed. Refresh and sign in again."}, 403)
            return None
        return actor

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/" or path in ("/app.js", "/styles.css", "/overrides.css", "/favicon.svg", "/mobile.html", "/mobile.js"):
            name = "index.html" if path == "/" else path.lstrip("/")
            file = STATIC / name
            if not file.is_file():
                self._json({"error":"Not found"}, 404); return
            data = file.read_bytes()
            mime = {".html":"text/html; charset=utf-8", ".js":"text/javascript; charset=utf-8", ".css":"text/css; charset=utf-8", ".svg":"image/svg+xml"}.get(file.suffix,"application/octet-stream")
            self.send_response(200); self._headers(mime, len(data)); self.end_headers(); self.wfile.write(data); return
        if path == "/rootCA.cer":
            cert_file = ROOT / "certs" / "rootCA.cer"
            if not cert_file.is_file(): self._json({"error":"Local HTTPS trust certificate is not configured."},404); return
            data=cert_file.read_bytes();self.send_response(200);self._headers("application/pkix-cert",len(data));self.send_header("Content-Disposition","attachment; filename=aegis-local-root.cer");self.end_headers();self.wfile.write(data);return
        if path == "/api/session":
            actor = _verify_session(self)
            self._json({"authenticated": bool(actor), "username": actor, "mode": MODE,
                        "csrf": _csrf_cookie(self) if actor else ""}, 200); return
        if path == "/healthz":
            self._json({"status":"ok","time":utc_now()},200); return
        if path == "/api/login":
            self._json({"error":"Use POST to sign in."}, 405); return
        actor = self._actor()
        if not actor: return
        if path == "/api/health":
            ready, msg = vision_ready()
            self._json({"status":"ok", "mode":MODE, "time":utc_now(), "vision_ready":ready,
                        "vision_message":msg, "database":"sqlite", "uptime_seconds":int(time.monotonic()-STARTED)}); return
        if path == "/api/overview": self._json(build_overview()); return
        if path == "/api/cameras": self._json(_cameras()); return
        if path == "/api/zones": self._json(_zones()); return
        if path == "/api/incidents":
            query = parse_qs(urlsplit(self.path).query)
            status = query.get("status", [""])[0]
            severity = query.get("severity", [""])[0]
            where, args = [], []
            if MODE == "live": where.append("source!='simulation'")
            if status in ("open","acknowledged","resolved"): where.append("status=?"); args.append(status)
            if severity in ("normal","caution","high","critical"): where.append("severity=?"); args.append(severity)
            sql = "SELECT * FROM incidents" + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY created_at DESC LIMIT 200"
            rows = STORE.rows(sql, tuple(args))
            for row in rows: row["notes"] = json.loads(row["notes"])
            self._json(rows); return
        if path == "/api/analytics": self._json(self._analytics()); return
        if path == "/api/audit": self._json(STORE.rows("SELECT * FROM audit_log ORDER BY id DESC LIMIT 200")); return
        if path == "/api/events": self._events(); return
        if path.startswith("/api/cameras/") and path.endswith("/stream"):
            self._camera_stream(path.split("/")[3]); return
        if path == "/api/reports/incidents.csv": self._csv(); return
        self._json({"error":"Not found"}, 404)

    def _analytics(self) -> dict:
        zones = _zones()
        source_filter = "simulation" if MODE == "demo" else "camera_model"
        series = []
        for z in zones:
            rows = STORE.rows("SELECT at,occupancy,density,inflow,outflow,source FROM snapshots WHERE zone_id=? AND source=? ORDER BY id DESC LIMIT 60", (z["id"],source_filter))[::-1]
            series.append({"zone_id":z["id"],"name":z["name"],"source":source_filter,
                           "points":[{"at":r["at"],"occupancy":r["occupancy"],"density":r["density"],"inflow":None if MODE == "live" else r["inflow"],"outflow":None if MODE == "live" else r["outflow"]} for r in rows]})
        incident_sql = "SELECT severity,COUNT(*) AS count FROM incidents"
        if MODE == "live": incident_sql += " WHERE source!='simulation'"
        return {"mode":MODE,"zones":series,"incidents":STORE.rows(incident_sql + " GROUP BY severity"),
                "retention_note":"Snapshots are aggregated. Configure a reviewed retention schedule before field use."}

    def _events(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Accel-Buffering", "no")
        self.end_headers()
        try:
            while True:
                payload = json.dumps({"type":"overview","data":build_overview()}, separators=(",", ":"))
                self.wfile.write(f"event: update\ndata: {payload}\n\n".encode())
                self.wfile.flush()
                time.sleep(5)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def _camera_stream(self, camera_id: str) -> None:
        cam = STORE.one("SELECT * FROM cameras WHERE id=?", (camera_id,))
        if not cam or cam["source"] not in REAL_CAMERA_SOURCES:
            self._json({"error":"This camera has no real video source."}, 404); return
        worker = CAMERA_MANAGER.get(camera_id)
        if not worker:
            self._json({"error":"Camera is not connected. Test the stream first."}, 409); return
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            while not worker.stop_event.is_set():
                snap = worker.snapshot()
                if snap["frame"]:
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + str(len(snap["frame"])).encode() + b"\r\n\r\n" + snap["frame"] + b"\r\n")
                    self.wfile.flush()
                else:
                    time.sleep(.1)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def _csv(self) -> None:
        csv_sql = "SELECT id,category,severity,title,location,status,source,created_at,acknowledged_at,resolved_at,assignee FROM incidents"
        if MODE == "live": csv_sql += " WHERE source!='simulation'"
        rows = STORE.rows(csv_sql + " ORDER BY created_at DESC")
        out = io.StringIO(); writer = csv.DictWriter(out, fieldnames=list(rows[0]) if rows else ["id","category","severity","title","location","status","source","created_at","acknowledged_at","resolved_at","assignee"])
        writer.writeheader(); writer.writerows(rows)
        raw = out.getvalue().encode("utf-8-sig")
        self.send_response(200); self._headers("text/csv; charset=utf-8", len(raw)); self.send_header("Content-Disposition", "attachment; filename=aegis-incidents.csv"); self.end_headers(); self.wfile.write(raw)

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/mobile/connect":
            self._mobile_connect(); return
        if path.startswith("/api/mobile/") and path.endswith("/frame"):
            self._mobile_frame(path.split("/")[3]); return
        if path.startswith("/api/mobile/") and path.endswith("/disconnect"):
            self._mobile_disconnect(path.split("/")[3]); return
        if path == "/api/login":
            try: body = self._body()
            except Exception as exc: self._json({"error":str(exc)},400); return
            username = str(body.get("username", ""))[:100]
            password = str(body.get("password", ""))[:512]
            client = self.client_address[0]
            with LOGIN_LOCK:
                recent = [t for t in LOGIN_ATTEMPTS.get(client, []) if time.time()-t < 60]
                if len(recent) >= 8:
                    LOGIN_ATTEMPTS[client] = recent
                    self._json({"error":"Too many sign-in attempts. Wait one minute and try again."},429); return
                recent.append(time.time()); LOGIN_ATTEMPTS[client] = recent
            if not _verify_password(username, password):
                time.sleep(.15)
                self._json({"error":"Incorrect username or password."},401); return
            with LOGIN_LOCK: LOGIN_ATTEMPTS.pop(client, None)
            csrf = secrets.token_urlsafe(24)
            payload = f"{username}|{int(time.time())+8*3600}|{secrets.token_hex(16)}"
            token = base64.urlsafe_b64encode(payload.encode()).decode().rstrip("=")
            session = token + "." + _session_signature(token)
            self.send_response(200)
            self._headers(length=2)
            secure = "; Secure" if TLS_CERT or os.getenv("AEGIS_HTTPS_TERMINATION", "0") == "1" else ""
            self.send_header("Set-Cookie", f"aegis_session={session}; Path=/; HttpOnly; SameSite=Strict; Max-Age=28800{secure}")
            self.send_header("Set-Cookie", f"aegis_csrf={csrf}; Path=/; SameSite=Strict; Max-Age=28800{secure}")
            self.end_headers(); self.wfile.write(b"{}"); return
        if path == "/api/logout":
            if not self._actor(write=True): return
            self.send_response(200); self._headers(length=2)
            self.send_header("Set-Cookie","aegis_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0")
            self.send_header("Set-Cookie","aegis_csrf=; Path=/; SameSite=Strict; Max-Age=0")
            self.end_headers(); self.wfile.write(b"{}"); return
        actor = self._actor(write=True)
        if not actor: return
        try: body = self._body()
        except json.JSONDecodeError: self._json({"error":"Malformed JSON."},400); return
        except ValueError as exc: self._json({"error":str(exc)},400); return
        try:
            if path == "/api/mobile/pair": _mobile_pair_create(self, actor); return
            if path == "/api/cameras": self._create_camera(body, actor); return
            if path == "/api/incidents": self._create_incident(body, actor); return
            if path == "/api/zones": self._create_zone(body, actor); return
            if path.startswith("/api/cameras/") and path.endswith("/test"):
                self._test_camera(path.split("/")[3], actor); return
            if path.startswith("/api/incidents/") and path.endswith("/ack"):
                self._incident_action(path.split("/")[3], "ack", actor); return
            if path.startswith("/api/incidents/") and path.endswith("/resolve"):
                self._incident_action(path.split("/")[3], "resolve", actor, body); return
            self._json({"error":"Not found"},404)
        except (ValueError, KeyError) as exc: self._json({"error":str(exc)},400)
        except Exception as exc:
            print(f"API error {path}: {type(exc).__name__}: {exc}")
            self._json({"error":"The operation failed. Check service logs."},500)

    def _create_camera(self, body: dict, actor: str) -> None:
        name = str(body.get("name", "")).strip()[:100]
        if not name: raise ValueError("Camera name is required.")
        source = str(body.get("source", "webcam"))
        if source == "webcam":
            try:
                device_index = int(body.get("device_index", 0))
            except (TypeError, ValueError) as exc:
                raise ValueError("Webcam index must be a whole number between 0 and 32.") from exc
            if not 0 <= device_index <= 32:
                raise ValueError("Webcam index must be between 0 and 32.")
            uri = str(device_index)
            encrypted = ""
            source_label = "LOCAL WEBCAM"
        elif source == "rtsp":
            uri, embedded_auth = _sanitize_uri(str(body.get("rtsp_url", "")))
            username = str(body.get("username", ""))
            password = str(body.get("password", ""))
            auth = f"{username}:{password}" if username or password else embedded_auth
            encrypted = _encrypt_auth(auth)
            source_label = "RTSP · UNVERIFIED"
        else:
            raise ValueError("Choose a local webcam or an RTSP camera.")
        latitude, longitude = _geo_pair(body.get("latitude"), body.get("longitude"))
        image_boundary = _camera_polygon(body.get("image_boundary"))
        boundary_rule = str(body.get("boundary_rule", "safe"))
        if boundary_rule not in ("safe", "restricted"): raise ValueError("Boundary rule must be safe or restricted.")
        zid = str(body.get("zone_id", ""))
        if zid and not any(z["id"] == zid for z in _zones()): raise ValueError("Selected zone does not exist.")
        cid = "cam-" + secrets.token_hex(4)
        STORE.execute("INSERT INTO cameras(id,name,location,group_name,zone_id,source,status,uri,encrypted_auth,created_at,source_label,latitude,longitude,image_boundary,boundary_rule) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (cid,name,str(body.get("location","Unassigned"))[:120],str(body.get("group_name","General"))[:80],zid or None,source,"unverified",uri,encrypted,utc_now(),source_label,latitude,longitude,json.dumps(image_boundary),boundary_rule))
        STORE.audit(actor,"camera.create",cid,"Registered local webcam." if source == "webcam" else "Registered RTSP camera; credentials encrypted server-side.")
        self._json({"id":cid,"status":"unverified","message":"Saved. Test connection before displaying as live."},201)

    def _mobile_connect(self) -> None:
        if MODE != "live": self._json({"error":"Phone cameras are available only in live mode."},409); return
        authorization = self.headers.get("Authorization", "")
        pair_token = authorization.removeprefix("Pair ").strip()
        if not pair_token or pair_token == authorization:
            self._json({"error":"Scan a fresh pairing QR code."},401); return
        digest = _token_digest(pair_token)
        with MOBILE_LOCK:
            expires = MOBILE_PAIRS.pop(digest, 0)
        if expires < time.time(): self._json({"error":"Pairing QR expired or already used. Create a new QR code."},401); return
        try: body = self._body()
        except Exception as exc: self._json({"error":str(exc)},400); return
        name = str(body.get("name", "Mobile camera")).strip()[:100] or "Mobile camera"
        device_key = str(body.get("device_key", ""))
        if not 16 <= len(device_key) <= 64 or any(ch not in "0123456789abcdef-" for ch in device_key.lower()):
            self._json({"error":"Invalid mobile device identifier."},400); return
        camera = STORE.one("SELECT * FROM cameras WHERE source='mobile' AND mobile_device_key=?", (device_key,))
        if camera:
            STORE.execute("UPDATE cameras SET name=?,status='connecting',source_label='PHONE CAMERA · CONNECTING' WHERE id=?",(name,camera["id"]))
            camera_id = camera["id"]
        else:
            camera_id = "phone-" + secrets.token_hex(5)
            STORE.execute("INSERT INTO cameras(id,name,location,group_name,source,status,created_at,source_label,mobile_device_key) VALUES(?,?,?,?,?,?,?,?,?)",
                          (camera_id,name,"Location pending","Mobile cameras","mobile","connecting",utc_now(),"PHONE CAMERA · CONNECTING",device_key))
            camera = STORE.one("SELECT * FROM cameras WHERE id=?", (camera_id,))
        with MOBILE_LOCK:
            for old_digest, entry in list(MOBILE_TOKENS.items()):
                if entry["camera_id"] == camera_id: MOBILE_TOKENS.pop(old_digest, None)
        token = secrets.token_urlsafe(40)
        with MOBILE_LOCK: MOBILE_TOKENS[_token_digest(token)] = {"camera_id":camera_id,"expires":time.time()+12*3600}
        camera = STORE.one("SELECT * FROM cameras WHERE id=?", (camera_id,)) or camera
        try: camera["image_boundary"] = json.loads(camera.get("image_boundary") or "[]")
        except (TypeError,ValueError): camera["image_boundary"] = []
        try: CAMERA_MANAGER.start(camera, "")
        except VisionUnavailable as exc:
            STORE.execute("UPDATE cameras SET status='offline' WHERE id=?",(camera_id,))
            self._json({"error":str(exc)},503); return
        STORE.audit("paired mobile client","mobile.pair.connect",camera_id,"Phone camera paired; video and optional GPS are streamed while sharing is active.")
        self._json({"camera_id":camera_id,"camera_name":name,"ingest_token":token,
                    "frame_interval_ms":500,"message":"Phone camera is paired. Start sending live frames."},200)

    def _mobile_frame(self, camera_id: str) -> None:
        authorization = self.headers.get("Authorization", "")
        token = authorization.removeprefix("Bearer ").strip()
        with MOBILE_LOCK:
            entry = MOBILE_TOKENS.get(_token_digest(token)) if token else None
            if entry and entry["expires"] < time.time():
                MOBILE_TOKENS.pop(_token_digest(token), None); entry = None
        if not entry or entry["camera_id"] != camera_id:
            self._json({"error":"Phone session expired. Scan a new pairing QR code."},401); return
        if self.headers.get("Content-Type", "").split(";",1)[0].lower() != "image/jpeg":
            self._json({"error":"Phone frames must use image/jpeg."},415); return
        try: length = int(self.headers.get("Content-Length", "0"))
        except ValueError: length = 0
        if length < 1 or length > 2_000_000:
            self._json({"error":"Frame must be between 1 byte and 2 MB."},413); return
        data = self.rfile.read(length)
        if len(data) != length: self._json({"error":"Incomplete camera frame."},400); return
        worker = CAMERA_MANAGER.get(camera_id)
        if not worker:
            self._json({"error":"Phone camera worker stopped. Scan a fresh pairing code."},409); return
        try: worker.push_mobile_jpeg(data)
        except ValueError as exc: self._json({"error":str(exc)},400); return
        latitude, longitude = self.headers.get("X-Camera-Latitude"), self.headers.get("X-Camera-Longitude")
        if latitude is not None or longitude is not None:
            try:
                lat, lon = _geo_pair(latitude, longitude)
                now=time.monotonic()
                with MOBILE_LOCK:
                    persist=now-MOBILE_GEO_WRITES.get(camera_id,now-30)>=30
                    if persist:MOBILE_GEO_WRITES[camera_id]=now
                if persist:
                    STORE.execute("UPDATE cameras SET latitude=?,longitude=?,location='Phone GPS location' WHERE id=?",(lat,lon,camera_id))
            except ValueError:
                pass
        self._json({"received":True,"at":utc_now()},202)

    def _mobile_disconnect(self, camera_id: str) -> None:
        token=self.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        digest=_token_digest(token) if token else ""
        with MOBILE_LOCK:
            entry=MOBILE_TOKENS.get(digest)
            if not entry or entry["camera_id"]!=camera_id or entry["expires"]<time.time():
                self._json({"error":"Phone session expired."},401); return
            MOBILE_TOKENS.pop(digest,None)
        CAMERA_MANAGER.stop(camera_id)
        STORE.execute("UPDATE cameras SET status='offline' WHERE id=? AND source='mobile'",(camera_id,))
        STORE.audit("paired mobile client","mobile.pair.disconnect",camera_id,"Phone camera sharing stopped.")
        self._json({"disconnected":True},200)

    def _test_camera(self, camera_id: str, actor: str) -> None:
        camera = STORE.one("SELECT * FROM cameras WHERE id=?", (camera_id,))
        if not camera: self._json({"error":"Camera not found."},404); return
        if camera["source"] not in REAL_CAMERA_SOURCES: self._json({"error":"Demo feeds are simulated and cannot be tested as live cameras."},400); return
        if camera["source"] == "mobile": self._json({"error":"Phone cameras connect by scanning a fresh pairing QR code on the phone."},400); return
        ready, msg = vision_ready()
        if not ready: self._json({"error":msg,"status":"unverified"},503); return
        uri = camera["uri"]
        try: camera["image_boundary"] = json.loads(camera.get("image_boundary") or "[]")
        except (TypeError, ValueError): camera["image_boundary"] = []
        if camera["source"] == "rtsp":
            auth = _decrypt_auth(camera.get("encrypted_auth") or "")
            if auth:
                username,password = auth.split(":",1) if ":" in auth else (auth,"")
                p = urlsplit(uri)
                uri = urlunsplit((p.scheme, f"{quote(username,safe='')}:{quote(password,safe='')}@{p.netloc}", p.path, "", ""))
        STORE.execute("UPDATE cameras SET status='connecting' WHERE id=?", (camera_id,))
        worker = CAMERA_MANAGER.start(camera, uri)
        worker.open_event.wait(10 if camera["source"] == "webcam" else 5)
        current = STORE.one("SELECT status FROM cameras WHERE id=?", (camera_id,))
        STORE.audit(actor,"camera.test",camera_id,"Connection test attempted.")
        if current and current["status"] == "online": self._json({"status":"online","message":"Camera connected. Person tracking is running; zone membership remains unmapped until calibrated."})
        elif current and current["status"] == "degraded": self._json({"status":"degraded","message":"Video connected, but inference is degraded. Review the vision adapter and model status."})
        elif current and current["status"] == "connecting": self._json({"status":"connecting","message":"Camera is still opening. Refresh the camera wall in a few seconds."},202)
        else: self._json({"status":"offline","message":worker.snapshot()["error"] or "No frame received before timeout."},502)

    def _create_incident(self, body: dict, actor: str) -> None:
        category = str(body.get("category","other"))
        severity = str(body.get("severity","caution"))
        if category not in ("flow","density","fire","fall","intrusion","blocked_exit","camera","environment","other"): raise ValueError("Unsupported incident category.")
        if severity not in ("normal","caution","high","critical"): raise ValueError("Unsupported severity.")
        title = str(body.get("title","")).strip()[:180]
        if not title: raise ValueError("Incident title is required.")
        zid = str(body.get("zone_id", ""))
        if zid and not any(z["id"] == zid for z in _zones()): raise ValueError("Selected zone does not exist.")
        iid = "INC-" + datetime.now(timezone.utc).strftime("%y%m%d") + "-" + secrets.token_hex(2).upper()
        now = utc_now()
        STORE.execute("INSERT INTO incidents(id,category,severity,title,location,zone_id,status,source,created_at,notes) VALUES(?,?,?,?,?,?,?,?,?,?)",
                      (iid,category,severity,title,str(body.get("location", ""))[:120],zid or None,"open","operator",now,json.dumps([{"at":now,"actor":actor,"text":"Incident created by operator."}])))
        STORE.audit(actor,"incident.create",iid,title)
        self._json({"id":iid,"status":"open"},201)

    def _incident_action(self, incident_id: str, action: str, actor: str, body: dict | None = None) -> None:
        row = STORE.one("SELECT * FROM incidents WHERE id=?", (incident_id,))
        if not row: self._json({"error":"Incident not found."},404); return
        if row["status"] == "resolved": self._json({"error":"Resolved incidents are immutable in this workflow."},409); return
        now = utc_now(); notes = json.loads(row["notes"])
        if action == "ack":
            STORE.execute("UPDATE incidents SET status='acknowledged',acknowledged_at=COALESCE(acknowledged_at,?),assignee=COALESCE(assignee,?) WHERE id=?",(now,actor,incident_id))
            notes.append({"at":now,"actor":actor,"text":"Incident acknowledged."})
        else:
            note = str((body or {}).get("note", "Resolved by operator."))[:500]
            STORE.execute("UPDATE incidents SET status='resolved',resolved_at=?,assignee=COALESCE(assignee,?) WHERE id=?",(now,actor,incident_id))
            notes.append({"at":now,"actor":actor,"text":note})
        STORE.execute("UPDATE incidents SET notes=? WHERE id=?",(json.dumps(notes),incident_id))
        STORE.audit(actor,f"incident.{action}",incident_id,notes[-1]["text"])
        self._json({"id":incident_id,"status":"acknowledged" if action=="ack" else "resolved"})

    def _create_zone(self, body: dict, actor: str) -> None:
        name = str(body.get("name", "")).strip()[:100]
        if not name: raise ValueError("Zone name is required.")
        capacity = int(body.get("capacity",0)); area = float(body.get("area_m2",0))
        dc=float(body.get("density_caution",1.2)); dh=float(body.get("density_high",2.0)); dx=float(body.get("density_critical",3.0))
        poly = body.get("boundary")
        if capacity < 1 or capacity > 1_000_000 or area <= 0 or area > 10_000_000: raise ValueError("Capacity and area must be positive, plausible values.")
        if not (0 < dc < dh < dx <= 20): raise ValueError("Density thresholds must increase: caution < high < critical, up to 20 people/m².")
        if not isinstance(poly,list) or len(poly)<3 or len(poly)>100 or any(not isinstance(p,list) or len(p)!=2 or any(not isinstance(n,(int,float)) or not 0<=n<=1 for n in p) for p in poly):
            raise ValueError("Boundary must be a polygon of normalized [x,y] coordinates between 0 and 1.")
        zid="z-"+secrets.token_hex(4)
        STORE.execute("INSERT INTO zones VALUES(?,?,?,?,?,?,?,?,?,?,?)",(zid,name,str(body.get("zone_type","general"))[:40],capacity,area,json.dumps(poly),dc,dh,dx,int(bool(body.get("safe",True))),utc_now()))
        STORE.audit(actor,"zone.create",zid,name)
        self._json({"id":zid},201)

    def do_PATCH(self) -> None:
        actor = self._actor(write=True)
        if not actor: return
        path = urlsplit(self.path).path
        try: body = self._body()
        except Exception as exc: self._json({"error":str(exc)},400); return
        if path.startswith("/api/cameras/"):
            camera_id = path.split("/")[3]
            camera = STORE.one("SELECT id FROM cameras WHERE id=?", (camera_id,))
            if not camera: self._json({"error":"Camera not found."},404); return
            updates = {}
            if "latitude" in body or "longitude" in body:
                if "latitude" not in body or "longitude" not in body:
                    self._json({"error":"Provide latitude and longitude together."},400); return
                try: latitude, longitude = _geo_pair(body.get("latitude"), body.get("longitude"))
                except ValueError as exc: self._json({"error":str(exc)},400); return
                updates["latitude"],updates["longitude"] = latitude,longitude
            if "image_boundary" in body:
                try: updates["image_boundary"] = json.dumps(_camera_polygon(body.get("image_boundary")))
                except ValueError as exc: self._json({"error":str(exc)},400); return
            if "boundary_rule" in body:
                rule = str(body.get("boundary_rule"))
                if rule not in ("safe", "restricted"):
                    self._json({"error":"Boundary rule must be safe or restricted."},400); return
                updates["boundary_rule"] = rule
            if "zone_id" in body:
                zone_id = str(body.get("zone_id") or "").strip()
                if zone_id and not any(z["id"] == zone_id for z in _zones()):
                    self._json({"error":"Selected zone does not exist."},400); return
                updates["zone_id"] = zone_id or None
            if not updates: self._json({"error":"No camera settings were supplied."},400); return
            STORE.execute("UPDATE cameras SET " + ",".join(f"{key}=?" for key in updates) + " WHERE id=?", (*updates.values(),camera_id))
            worker = CAMERA_MANAGER.get(camera_id)
            if worker and ("image_boundary" in updates or "boundary_rule" in updates):
                camera_now = STORE.one("SELECT image_boundary,boundary_rule FROM cameras WHERE id=?", (camera_id,)) or {}
                try: boundary = json.loads(camera_now.get("image_boundary") or "[]")
                except (TypeError, ValueError): boundary = []
                with worker.state_lock:
                    worker.image_boundary = boundary
                    worker.boundary_rule = camera_now.get("boundary_rule") or "safe"
            STORE.audit(actor,"camera.update",camera_id,json.dumps({key:value for key,value in updates.items() if key != "image_boundary"}) or "Updated camera boundary.")
            self._json({"id":camera_id,"updated":list(updates)}); return
        if path.startswith("/api/zones/"):
            zid = path.split("/")[3]
            z = STORE.one("SELECT * FROM zones WHERE id=?", (zid,))
            if not z: self._json({"error":"Zone not found."},404); return
            fields={}
            if "name" in body: fields["name"]=str(body["name"]).strip()[:100]
            if "capacity" in body:
                cap=int(body["capacity"])
                if not 1<=cap<=1_000_000: self._json({"error":"Capacity is out of range."},400); return
                fields["capacity"]=cap
            if "safe" in body: fields["safe"]=int(bool(body["safe"]))
            for key in ("density_caution","density_high","density_critical"):
                if key in body:
                    value=float(body[key])
                    if not 0<value<=20: self._json({"error":f"{key} is out of range."},400); return
                    fields[key]=value
            thresholds=[fields.get(k,z[k]) for k in ("density_caution","density_high","density_critical")]
            if not (0<thresholds[0]<thresholds[1]<thresholds[2]<=20):
                self._json({"error":"Density thresholds must increase: caution < high < critical."},400); return
            if fields:
                STORE.execute("UPDATE zones SET " + ",".join(f"{k}=?" for k in fields)+" WHERE id=?",(*fields.values(),zid))
                STORE.audit(actor,"zone.update",zid,json.dumps(fields))
            self._json({"id":zid,"updated":list(fields)}); return
        self._json({"error":"Not found"},404)

    def _security_headers_not_used(self):
        pass


STARTED = time.monotonic()


def main() -> None:
    scheme = "https" if TLS_CERT else "http"
    print(f"Aegis listening on {scheme}://{HOST}:{PORT} ({MODE} mode)")
    if HOST in ("0.0.0.0", "::"):
        print(f"LAN address candidate: {scheme}://{_lan_ip()}:{PORT}")
    if TLS_CERT:
        context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(TLS_CERT,TLS_KEY)
    if MODE == "demo": print("DEMO ONLY: synthetic readings and camera animation are not real monitoring.")
    ready,msg=vision_ready()
    print(f"Vision adapter: {'ready' if ready else 'not ready'} — {msg}")
    if MODE == "live" and RESTORE_CAMERA_ROWS:
        _restore_live_cameras()
        print(f"Reconnecting {len(RESTORE_CAMERA_ROWS)} previously active non-phone camera(s).")
    server=ThreadingHTTPServer((HOST,PORT),Handler)
    if TLS_CERT: server.socket=context.wrap_socket(server.socket,server_side=True)
    server.daemon_threads=True
    try: server.serve_forever()
    except KeyboardInterrupt: print("Stopping Aegis...")
    finally: CAMERA_MANAGER.close(); server.server_close()


if __name__ == "__main__":
    main()
