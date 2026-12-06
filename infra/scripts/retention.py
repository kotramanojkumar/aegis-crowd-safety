"""Legacy camera-media cleanup utility (retention is NOT a substitute for zero-persistence).

Data categories under CS_MEDIA_DIR:
- Prohibited camera-media persistence: `snapshots/`, `clips/`, and `uploads/` are no longer
  written by the application (enforced in code). This script cleans up legacy `snapshots/`
  and `clips/` artifacts only when explicitly executed by an operator.
- Permitted floor-plan storage: `floorplans/` (venue configuration assets, preserved).
- Permitted text/PDF operational documents: `attachments/` (incident .txt/.pdf notes, preserved).
- Any separately approved operational records are preserved unless explicitly purged.
"""
from __future__ import annotations

import time
from pathlib import Path

from backend.app.config import get_settings
from backend.app.db import SessionLocal
from backend.app.models import VenueSettings


def run_retention_cleanup(dry_run: bool = False) -> int:
    db = SessionLocal()
    try:
        venue = db.query(VenueSettings).filter(VenueSettings.id == 1).first()
        days = venue.retention_days if venue else 14
    finally:
        db.close()

    media_root = Path(get_settings().media_dir)
    cutoff = time.time() - days * 86400
    removed = 0
    for sub in ("snapshots", "clips"):
        folder = media_root / sub
        if not folder.exists():
            continue
        for p in folder.rglob("*"):
            if p.is_file() and p.stat().st_mtime < cutoff:
                if not dry_run:
                    p.unlink(missing_ok=True)
                removed += 1
    return removed


if __name__ == "__main__":
    count = run_retention_cleanup()
    print(f"Retention cleanup removed {count} expired media files.")
