"""Small SQLite persistence layer for the runnable single-host prototype."""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import sqlite3
import threading
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


class Store:
    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self._migrate()
        self._seed()

    def connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _migrate(self) -> None:
        with closing(self.connect()) as db:
            db.executescript("""
            PRAGMA journal_mode=WAL;
            CREATE TABLE IF NOT EXISTS users (
              id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, salt TEXT NOT NULL,
              password_hash TEXT NOT NULL, role TEXT NOT NULL, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS cameras (
              id TEXT PRIMARY KEY, name TEXT NOT NULL, location TEXT NOT NULL,
              group_name TEXT NOT NULL, zone_id TEXT, source TEXT NOT NULL,
              status TEXT NOT NULL, uri TEXT, encrypted_auth TEXT,
              resolution TEXT, fps REAL NOT NULL DEFAULT 0, latency_ms INTEGER,
              dropped_frames INTEGER NOT NULL DEFAULT 0, last_seen TEXT,
              created_at TEXT NOT NULL, source_label TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS zones (
              id TEXT PRIMARY KEY, name TEXT NOT NULL, zone_type TEXT NOT NULL,
              capacity INTEGER NOT NULL, area_m2 REAL NOT NULL,
              boundary TEXT NOT NULL, density_caution REAL NOT NULL,
              density_high REAL NOT NULL, density_critical REAL NOT NULL,
              safe INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS snapshots (
              id INTEGER PRIMARY KEY AUTOINCREMENT, zone_id TEXT NOT NULL,
              at TEXT NOT NULL, occupancy INTEGER NOT NULL, density REAL NOT NULL,
              inflow REAL NOT NULL, outflow REAL NOT NULL, stagnation REAL NOT NULL,
              source TEXT NOT NULL, FOREIGN KEY(zone_id) REFERENCES zones(id)
            );
            CREATE INDEX IF NOT EXISTS idx_snapshots_zone_at ON snapshots(zone_id, at);
            CREATE TABLE IF NOT EXISTS incidents (
              id TEXT PRIMARY KEY, category TEXT NOT NULL, severity TEXT NOT NULL,
              title TEXT NOT NULL, location TEXT NOT NULL, camera_id TEXT, zone_id TEXT,
              confidence REAL, status TEXT NOT NULL, assignee TEXT,
              source TEXT NOT NULL, created_at TEXT NOT NULL, acknowledged_at TEXT,
              resolved_at TEXT, notes TEXT NOT NULL DEFAULT '[]'
            );
            CREATE TABLE IF NOT EXISTS audit_log (
              id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT NOT NULL,
              action TEXT NOT NULL, target TEXT NOT NULL, detail TEXT NOT NULL
            );
            """)
            camera_columns = {row[1] for row in db.execute("PRAGMA table_info(cameras)").fetchall()}
            camera_migrations = {"latitude":"REAL", "longitude":"REAL", "image_boundary":"TEXT", "boundary_rule":"TEXT NOT NULL DEFAULT 'safe'", "mobile_device_key":"TEXT"}
            for column, column_type in camera_migrations.items():
                if column not in camera_columns:
                    db.execute(f"ALTER TABLE cameras ADD COLUMN {column} {column_type}")
            db.execute("CREATE INDEX IF NOT EXISTS idx_cameras_mobile_device_key ON cameras(source,mobile_device_key)")
            db.commit()

    def _seed(self) -> None:
        mode = os.getenv("AEGIS_MODE", "live").lower()
        with self.lock, closing(self.connect()) as db:
            if not db.execute("SELECT 1 FROM users LIMIT 1").fetchone():
                username = os.getenv("AEGIS_ADMIN_USER", "demo" if mode == "demo" else "")
                password = os.getenv("AEGIS_ADMIN_PASSWORD", "demo" if mode == "demo" else "")
                if not username or not password:
                    raise RuntimeError("Set AEGIS_ADMIN_USER and AEGIS_ADMIN_PASSWORD before first startup.")
                salt = secrets.token_bytes(16)
                digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
                db.execute("INSERT INTO users VALUES(?,?,?,?,?,?)", (
                    secrets.token_hex(12), username, salt.hex(), digest.hex(), "admin", utc_now()))
            # Live deployments start with no invented venue, camera, incident, or history.
            if mode != "demo":
                db.commit()
                return
            if not db.execute("SELECT 1 FROM zones LIMIT 1").fetchone():
                zones = [
                    ("z-plaza", "North arrival plaza", "entrance", 520, 325.0, [[.06,.14],[.43,.14],[.43,.49],[.06,.49]], 1.2, 2.0, 3.0, 1),
                    ("z-queue", "East queue corridor", "queue", 260, 105.0, [[.47,.14],[.78,.14],[.78,.49],[.47,.49]], 1.0, 1.7, 2.5, 1),
                    ("z-platform", "Central concourse", "corridor", 680, 420.0, [[.18,.55],[.73,.55],[.73,.88],[.18,.88]], 1.3, 2.1, 3.1, 1),
                    ("z-restrict", "Service access lane", "restricted", 40, 54.0, [[.82,.16],[.96,.16],[.96,.49],[.82,.49]], .8, 1.5, 2.4, 0),
                ]
                for zid, name, typ, cap, area, poly, dc, dh, dx, safe in zones:
                    db.execute("INSERT INTO zones VALUES(?,?,?,?,?,?,?,?,?,?,?)", (
                        zid,name,typ,cap,area,json.dumps(poly),dc,dh,dx,safe,utc_now()))
            if not db.execute("SELECT 1 FROM cameras LIMIT 1").fetchone():
                cameras = [
                    ("cam-01", "North Gate 01", "North arrival plaza", "Entrances", "z-plaza"),
                    ("cam-02", "North Gate 02", "North arrival plaza", "Entrances", "z-plaza"),
                    ("cam-03", "Queue East", "East queue corridor", "Queues", "z-queue"),
                    ("cam-04", "Concourse A", "Central concourse", "Corridors", "z-platform"),
                    ("cam-05", "Service Lane", "Service access lane", "Emergency zone", "z-restrict"),
                    ("cam-06", "South Exit", "South exit corridor", "Exits", "z-platform"),
                ]
                for cid,name,loc,grp,zid in cameras:
                    db.execute("INSERT INTO cameras(id,name,location,group_name,zone_id,source,status,created_at,source_label) VALUES(?,?,?,?,?,?,?,?,?)", (
                        cid,name,loc,grp,zid,"demo","simulation",utc_now(),"SIMULATED"))
            if not db.execute("SELECT 1 FROM incidents LIMIT 1").fetchone():
                now = utc_now()
                db.execute("INSERT INTO incidents(id,category,severity,title,location,camera_id,zone_id,confidence,status,source,created_at,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (
                    "DRILL-204", "flow", "high", "Queue building at east corridor", "East queue corridor", "cam-03", "z-queue", .78, "open", "simulation", now,
                    json.dumps([{"at":now,"actor":"Aegis simulator","text":"Training scenario. Verify conditions before response."}])))
                db.execute("INSERT INTO incidents(id,category,severity,title,location,camera_id,zone_id,confidence,status,source,created_at,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)", (
                    "DRILL-198", "camera", "caution", "Camera 05 unavailable", "Service access lane", "cam-05", "z-restrict", .99, "acknowledged", "simulation", now,
                    json.dumps([{"at":now,"actor":"Aegis simulator","text":"Example camera health incident."}])))
            db.commit()

    def user(self, username: str) -> dict[str, Any] | None:
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        return dict(row) if row else None

    def rows(self, query: str, args: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute(query, args).fetchall()]

    def one(self, query: str, args: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with closing(self.connect()) as db:
            row = db.execute(query, args).fetchone()
        return dict(row) if row else None

    def execute(self, query: str, args: tuple[Any, ...] = ()) -> int:
        with self.lock, closing(self.connect()) as db:
            cur = db.execute(query, args)
            db.commit()
            return cur.rowcount

    def audit(self, actor: str, action: str, target: str, detail: str = "") -> None:
        with self.lock, closing(self.connect()) as db:
            db.execute("INSERT INTO audit_log(at,actor,action,target,detail) VALUES(?,?,?,?,?)",
                       (utc_now(), actor, action, target, detail[:500]))
            db.commit()
