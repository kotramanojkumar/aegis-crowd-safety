"""Phase 5.6: Bounded idempotent background job queue with retries and dead-letter handling."""
from __future__ import annotations

import logging
import threading
import uuid
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable

logger = logging.getLogger("crowdsafety.jobs")


@dataclass
class JobRecord:
    id: str
    idempotency_key: str
    job_type: str
    status: str = "queued"  # queued | running | completed | dead_letter
    attempts: int = 0
    max_retries: int = 2
    last_error: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: str | None = None


class BackgroundJobQueue:
    """Lightweight bounded worker pool (zero external broker required for single-node deployments)."""

    def __init__(self, max_workers: int = 2, max_queue: int = 128) -> None:
        self._executor = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="cg-job")
        self._lock = threading.Lock()
        self._jobs: dict[str, JobRecord] = {}
        self._idempotency: dict[str, str] = {}
        self._dead_letters: deque[JobRecord] = deque(maxlen=50)
        self.max_queue = max_queue

    def submit(
        self,
        job_type: str,
        fn: Callable[..., Any],
        *args: Any,
        idempotency_key: str = "",
        max_retries: int = 2,
        **kwargs: Any,
    ) -> JobRecord:
        with self._lock:
            if idempotency_key and idempotency_key in self._idempotency:
                existing_id = self._idempotency[idempotency_key]
                if existing_id in self._jobs:
                    return self._jobs[existing_id]
            active_count = sum(1 for j in self._jobs.values() if j.status in ("queued", "running"))
            if active_count >= self.max_queue:
                raise RuntimeError("Background job queue capacity reached")

            jid = uuid.uuid4().hex[:12]
            rec = JobRecord(id=jid, idempotency_key=idempotency_key or jid, job_type=job_type, max_retries=max_retries)
            self._jobs[jid] = rec
            if idempotency_key:
                self._idempotency[idempotency_key] = jid

        self._executor.submit(self._run_with_retry, rec, fn, args, kwargs)
        return rec

    def _run_with_retry(self, rec: JobRecord, fn: Callable[..., Any], args: tuple, kwargs: dict) -> None:
        while rec.attempts <= rec.max_retries:
            rec.status = "running"
            rec.attempts += 1
            try:
                fn(*args, **kwargs)
                rec.status = "completed"
                rec.completed_at = datetime.now(timezone.utc).isoformat()
                return
            except Exception as exc:
                rec.last_error = str(exc)[:300]
                logger.warning("Job %s (%s) attempt %d failed: %s", rec.id, rec.job_type, rec.attempts, rec.last_error)
        rec.status = "dead_letter"
        with self._lock:
            self._dead_letters.append(rec)

    def stats(self) -> dict:
        with self._lock:
            jobs = list(self._jobs.values())
            return {
                "queued": sum(1 for j in jobs if j.status == "queued"),
                "running": sum(1 for j in jobs if j.status == "running"),
                "completed": sum(1 for j in jobs if j.status == "completed"),
                "dead_letter_count": len(self._dead_letters),
                "dead_letters": [
                    {"id": d.id, "job_type": d.job_type, "attempts": d.attempts, "last_error": d.last_error}
                    for d in list(self._dead_letters)[-10:]
                ],
            }


_QUEUE = BackgroundJobQueue()


def get_job_queue() -> BackgroundJobQueue:
    return _QUEUE
