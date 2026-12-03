# Recovery Status

- **Last Verified State:** All 23 backend/vision tests passing (`pytest tests/backend -v`), frontend production bundle built (`frontend/dist`), and unified server runnable on port `8080` (or `8000` when free).
- **Port Note:** Another local `uv` Python process (`PID 27200`) was bound to `127.0.0.1:8000`; use port `8080` (`http://localhost:8080`) or free port `8000` before launching.
- **Database:** `data/crowdsafety.sqlite3` preserved with `ensure_sqlite_columns` automatic schema guard.
