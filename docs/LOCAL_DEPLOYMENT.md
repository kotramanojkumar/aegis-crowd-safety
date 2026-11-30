# Local Deployment Guide (Mode B — Windows)

See [`infra/local/LOCAL_DEPLOYMENT.md`](../infra/local/LOCAL_DEPLOYMENT.md) for the complete Windows local installation, startup, shutdown, offline validation, and SQLite persistence guide.

## Quick Commands (PowerShell from `E:\One Man`)
```powershell
.\infra\local\install_local.ps1
.\infra\local\start_local.ps1
.\infra\local\stop_local.ps1
```
- **Local Dashboard**: `http://127.0.0.1:5173`
- **Local Responder PWA**: `http://127.0.0.1:5174`
- **Local Backend**: `http://127.0.0.1:8000` (`/health`, `/ready`)
- **Local Persistent DB**: `infra/local/aegis_local.db` (`SQLiteAegisRepository`)
