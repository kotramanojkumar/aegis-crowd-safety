"""Persistent bounded SQLite outbox and exponential-backoff cloud sync worker.

Ensures zero raw video frames are ever queued or uploaded. Only metadata-only
operational events (telemetry counts, incident upserts, camera health) are persisted
in a bounded local SQLite WAL queue surviving process and machine restarts.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable, Literal

SyncState = Literal["CONNECTED", "OFFLINE", "SYNC_PENDING", "SYNC_FAILED"]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True, slots=True)
class EdgeSyncEvent:
    """Metadata-only operational event queued for outbound cloud synchronization."""

    event_id: str
    edge_id: str
    seq: int
    event_type: str
    event_ts: str
    payload: dict[str, Any]
    attempts: int = 0


@dataclass(frozen=True, slots=True)
class SyncStatusSnapshot:
    """Observable synchronization state for dashboard & edge health reporting."""

    edge_id: str
    state: SyncState
    pending_count: int
    last_sync_at: str | None
    last_error: str | None


class PersistentEdgeOutbox:
    """Bounded, restart-safe SQLite outbox with monotonic sequence numbers."""

    def __init__(
        self,
        db_path: str | Path,
        *,
        edge_id: str = "edge-local-01",
        max_queue_size: int = 10_000,
    ) -> None:
        if max_queue_size < 1:
            raise ValueError("max_queue_size must be >= 1")
        self._db_path = Path(db_path)
        if str(self._db_path) != ":memory:":
            self._db_path.parent.mkdir(parents=True, exist_ok=True)
        self._edge_id = edge_id
        self._max_queue_size = int(max_queue_size)
        self._lock = threading.RLock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self._db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS edge_sync_state (
                    edge_id TEXT PRIMARY KEY,
                    last_seq INTEGER NOT NULL DEFAULT 0,
                    last_sync_at TEXT,
                    last_error TEXT
                );
                CREATE TABLE IF NOT EXISTS edge_outbox (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    edge_id TEXT NOT NULL,
                    seq INTEGER NOT NULL,
                    event_type TEXT NOT NULL,
                    event_ts TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    next_retry_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_outbox_retry ON edge_outbox (next_retry_at, seq);
                """
            )
            conn.execute(
                "INSERT OR IGNORE INTO edge_sync_state (edge_id, last_seq) VALUES (?, 0)",
                (self._edge_id,),
            )
            conn.commit()

    def enqueue(
        self,
        *,
        event_type: str,
        payload: dict[str, Any],
        event_id: str | None = None,
        event_ts: datetime | None = None,
    ) -> EdgeSyncEvent:
        """Persist a metadata-only event to the bounded outbox, dropping oldest if full."""
        for forbidden_key in ("frame_data", "frame_b64", "image_b64", "raw_frame"):
            if forbidden_key in payload:
                raise ValueError(f"Raw media field {forbidden_key!r} is forbidden in sync outbox.")

        eid = event_id or str(uuid.uuid4())
        ts_iso = (event_ts or _utc_now()).astimezone(timezone.utc).isoformat()
        payload_str = json.dumps(payload, separators=(",", ":"), sort_keys=True)

        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT last_seq FROM edge_sync_state WHERE edge_id = ?",
                (self._edge_id,),
            ).fetchone()
            next_seq = int(row["last_seq"]) + 1 if row else 1
            conn.execute(
                "UPDATE edge_sync_state SET last_seq = ? WHERE edge_id = ?",
                (next_seq, self._edge_id),
            )

            # Enforce bounded queue size: drop oldest unacknowledged row if at capacity
            cnt_row = conn.execute("SELECT COUNT(*) AS c FROM edge_outbox").fetchone()
            if cnt_row and int(cnt_row["c"]) >= self._max_queue_size:
                overflow = int(cnt_row["c"]) - self._max_queue_size + 1
                conn.execute(
                    "DELETE FROM edge_outbox WHERE id IN (SELECT id FROM edge_outbox ORDER BY id ASC LIMIT ?)",
                    (overflow,),
                )

            conn.execute(
                """
                INSERT INTO edge_outbox (event_id, edge_id, seq, event_type, event_ts, payload_json, attempts, next_retry_at)
                VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                """,
                (eid, self._edge_id, next_seq, event_type, ts_iso, payload_str, ts_iso),
            )
            conn.commit()

        return EdgeSyncEvent(
            event_id=eid,
            edge_id=self._edge_id,
            seq=next_seq,
            event_type=event_type,
            event_ts=ts_iso,
            payload=dict(payload),
            attempts=0,
        )

    def pending_count(self) -> int:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS c FROM edge_outbox").fetchone()
            return int(row["c"]) if row else 0

    def peek_due(self, *, limit: int = 50, now: datetime | None = None) -> list[EdgeSyncEvent]:
        ref_iso = (now or _utc_now()).astimezone(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT event_id, edge_id, seq, event_type, event_ts, payload_json, attempts
                FROM edge_outbox
                WHERE next_retry_at <= ?
                ORDER BY seq ASC
                LIMIT ?
                """,
                (ref_iso, limit),
            ).fetchall()
        return [
            EdgeSyncEvent(
                event_id=r["event_id"],
                edge_id=r["edge_id"],
                seq=int(r["seq"]),
                event_type=r["event_type"],
                event_ts=r["event_ts"],
                payload=json.loads(r["payload_json"]),
                attempts=int(r["attempts"]),
            )
            for r in rows
        ]

    def mark_acked(self, event_ids: list[str], *, now: datetime | None = None) -> int:
        """Delete events only after server acknowledgement."""
        if not event_ids:
            return 0
        ts_iso = (now or _utc_now()).astimezone(timezone.utc).isoformat()
        with self._lock, self._connect() as conn:
            placeholders = ",".join("?" for _ in event_ids)
            cur = conn.execute(
                f"DELETE FROM edge_outbox WHERE event_id IN ({placeholders})",
                tuple(event_ids),
            )
            conn.execute(
                "UPDATE edge_sync_state SET last_sync_at = ?, last_error = NULL WHERE edge_id = ?",
                (ts_iso, self._edge_id),
            )
            conn.commit()
            return int(cur.rowcount)

    def mark_retry(
        self,
        event_ids: list[str],
        *,
        error: str,
        base_backoff_s: float = 2.0,
        max_backoff_s: float = 120.0,
        now: datetime | None = None,
    ) -> None:
        """Schedule exponential backoff retry on failed outbound sync."""
        if not event_ids:
            return
        ref = (now or _utc_now()).astimezone(timezone.utc)
        with self._lock, self._connect() as conn:
            for eid in event_ids:
                row = conn.execute(
                    "SELECT attempts FROM edge_outbox WHERE event_id = ?",
                    (eid,),
                ).fetchone()
                attempts = (int(row["attempts"]) + 1) if row else 1
                delay = min(max_backoff_s, base_backoff_s * (2 ** min(attempts - 1, 10)))
                next_ts = (ref + timedelta(seconds=delay)).isoformat()
                conn.execute(
                    "UPDATE edge_outbox SET attempts = ?, next_retry_at = ? WHERE event_id = ?",
                    (attempts, next_ts, eid),
                )
            conn.execute(
                "UPDATE edge_sync_state SET last_error = ? WHERE edge_id = ?",
                (error[:500], self._edge_id),
            )
            conn.commit()

    def status(self) -> SyncStatusSnapshot:
        with self._lock, self._connect() as conn:
            st = conn.execute(
                "SELECT last_sync_at, last_error FROM edge_sync_state WHERE edge_id = ?",
                (self._edge_id,),
            ).fetchone()
            pending = self.pending_count()
        last_sync = st["last_sync_at"] if st else None
        last_err = st["last_error"] if st else None
        if last_err:
            state: SyncState = "SYNC_FAILED" if pending > 0 else "OFFLINE"
        elif pending > 0:
            state = "SYNC_PENDING"
        else:
            state = "CONNECTED"
        return SyncStatusSnapshot(
            edge_id=self._edge_id,
            state=state,
            pending_count=pending,
            last_sync_at=last_sync,
            last_error=last_err,
        )


TransportFn = Callable[[str, dict[str, Any], dict[str, str]], tuple[int, dict[str, Any]]]


def _default_http_post(url: str, body: dict[str, Any], headers: dict[str, str]) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            raw = resp.read().decode("utf-8")
            return int(resp.status), json.loads(raw) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        return int(exc.code), {"detail": raw}


class CloudSyncWorker:
    """Outbound-only sync client pushing bounded batches to the cloud backend."""

    def __init__(
        self,
        outbox: PersistentEdgeOutbox,
        *,
        cloud_base_url: str,
        bearer_token: str,
        transport: TransportFn | None = None,
    ) -> None:
        self._outbox = outbox
        self._sync_url = f"{cloud_base_url.rstrip('/')}/api/v1/sync/events"
        self._bearer_token = bearer_token
        self._transport = transport or _default_http_post

    def flush_once(self, *, batch_size: int = 50, now: datetime | None = None) -> SyncStatusSnapshot:
        """Attempt one outbound batch sync; mark acked only on 2xx acknowledgement."""
        due = self._outbox.peek_due(limit=batch_size, now=now)
        if not due:
            return self._outbox.status()

        body = {
            "edge_id": due[0].edge_id,
            "events": [
                {
                    "event_id": ev.event_id,
                    "edge_id": ev.edge_id,
                    "seq": ev.seq,
                    "event_type": ev.event_type,
                    "event_ts": ev.event_ts,
                    "payload": ev.payload,
                }
                for ev in due
            ],
        }
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._bearer_token}",
        }
        try:
            code, resp_json = self._transport(self._sync_url, body, headers)
            if 200 <= code < 300:
                acked_ids = resp_json.get("acked_event_ids") or [ev.event_id for ev in due]
                self._outbox.mark_acked(list(acked_ids), now=now)
            else:
                self._outbox.mark_retry(
                    [ev.event_id for ev in due],
                    error=f"HTTP {code}: {resp_json.get('detail', 'sync rejected')}",
                    now=now,
                )
        except Exception as exc:
            self._outbox.mark_retry(
                [ev.event_id for ev in due],
                error=str(exc),
                now=now,
            )
        return self._outbox.status()
