"""Phase 6.11: SQLite Database Backup, Integrity Verification & Restore Utility (no video/frame persistence)."""
from __future__ import annotations

import hashlib
import sqlite3
import time
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def create_verified_backup(source_db: Path, backup_path: Path) -> dict:
    """Create a consistent SQLite online backup, run PRAGMA integrity_check, and compute SHA-256."""
    t0 = time.perf_counter()
    if not source_db.is_file():
        raise FileNotFoundError(f"Source database not found: {source_db}")
    backup_path.parent.mkdir(parents=True, exist_ok=True)

    src = sqlite3.connect(str(source_db))
    dst = sqlite3.connect(str(backup_path))
    try:
        src.backup(dst)
        check = dst.execute("PRAGMA integrity_check").fetchone()
        integrity_ok = bool(check and check[0] == "ok")
    finally:
        dst.close()
        src.close()

    digest = sha256_file(backup_path)
    return {
        "backup_path": str(backup_path),
        "size_bytes": backup_path.stat().st_size,
        "sha256": digest,
        "integrity_ok": integrity_ok,
        "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }


def restore_verified_backup(backup_path: Path, expected_sha256: str, target_db: Path) -> dict:
    """Verify SHA-256 and SQLite integrity before restoring backup to target_db."""
    t0 = time.perf_counter()
    if not backup_path.is_file():
        raise FileNotFoundError(f"Backup not found: {backup_path}")
    actual_sha = sha256_file(backup_path)
    if actual_sha != expected_sha256:
        raise ValueError("Backup SHA-256 mismatch — aborting restore")

    src = sqlite3.connect(str(backup_path))
    dst = sqlite3.connect(str(target_db))
    try:
        check = src.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise ValueError("Backup failed SQLite integrity_check")
        src.backup(dst)
    finally:
        dst.close()
        src.close()

    return {
        "restored_to": str(target_db),
        "verified_sha256": actual_sha,
        "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
    }
