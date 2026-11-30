# Aegis Crowd Safety — Operations & Recovery Runbook

This runbook covers day-2 operations, backup/restore, secret rotation, LAN HTTPS setup, native Windows hardware troubleshooting, OSRM map rebuilds, and privacy verification for **Aegis Crowd Safety**.

> **Architecture Reminder**: `aegis-postgres` (PostgreSQL 16 + PostGIS 3.4), `aegis-valkey` (Valkey 8), and `aegis-osrm` (OSRM MLD) run in Docker via `infra/docker-compose.yml`. The Python `/edge` service and `mediamtx.exe` run **natively on Windows** so USB UVC webcams are accessible via `cv2.CAP_DSHOW` and all video frames remain strictly in RAM (zero disk persistence).

---

## 1. PostgreSQL + PostGIS Backup & Restore (`pg_dump` / `pg_restore`)

The database runs in container `aegis-postgres` (`postgis/postgis:16-3.4`) with persistent volume `postgres_data`. Default database/user values are configured in `infra/.env` (`POSTGRES_USER=aegis`, `POSTGRES_DB=aegis_crowd_safety`).

### 1.1 Create a Logical Backup (`pg_dump`)

Use custom format (`-Fc`) so PostGIS geometries, spatial indexes, and schemas can be restored cleanly with `pg_restore`:

```powershell
New-Item -ItemType Directory -Force -Path backups
$ts = Get-Date -Format "yyyyMMdd-HHmmss"
docker exec -t aegis-postgres pg_dump `
  -U aegis `
  -d aegis_crowd_safety `
  -Fc `
  -f "/tmp/aegis-$ts.dump"

docker cp "aegis-postgres:/tmp/aegis-$ts.dump" "backups/aegis-$ts.dump"
docker exec -t aegis-postgres rm -f "/tmp/aegis-$ts.dump"
```

### 1.2 Restore from Backup (`pg_restore`)

1. Stop the backend API so no active connections hold locks on tables.
2. Copy the dump file into the container and restore into a clean database:

```powershell
$dumpFile = "backups\aegis-YYYYMMDD-HHMMSS.dump"
docker cp $dumpFile "aegis-postgres:/tmp/restore.dump"

# Terminate active sessions and recreate database with PostGIS
docker exec -t aegis-postgres psql -U aegis -d postgres -c `
  "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'aegis_crowd_safety' AND pid <> pg_backend_pid();"
docker exec -t aegis-postgres dropdb -U aegis --if-exists aegis_crowd_safety
docker exec -t aegis-postgres createdb -U aegis aegis_crowd_safety
docker exec -t aegis-postgres psql -U aegis -d aegis_crowd_safety -c "CREATE EXTENSION IF NOT EXISTS postgis;"

# Restore schema + data
docker exec -t aegis-postgres pg_restore `
  -U aegis `
  -d aegis_crowd_safety `
  --no-owner `
  --role=aegis `
  /tmp/restore.dump

docker exec -t aegis-postgres rm -f /tmp/restore.dump
```

### 1.3 Post-Restore Verification

```powershell
docker exec -t aegis-postgres pg_isready -U aegis -d aegis_crowd_safety
docker exec -t aegis-postgres psql -U aegis -d aegis_crowd_safety -c "SELECT PostGIS_Full_Version();"
docker exec -t aegis-postgres psql -U aegis -d aegis_crowd_safety -c "\dt"
```

---

## 2. Valkey 8 Persistence & Recovery

Valkey 8 (`valkey/valkey:8-alpine`, BSD-3-Clause) runs in container `aegis-valkey` with volume `valkey_data` mounted at `/data`. Valkey stores ephemeral responder GPS locations, pairing codes, and pub/sub state.

### 2.1 Snapshot & Backup (`BGSAVE`)

Trigger an asynchronous RDB snapshot and verify completion before copying `dump.rdb`:

```powershell
New-Item -ItemType Directory -Force -Path backups
$before = docker exec -t aegis-valkey valkey-cli LASTSAVE
docker exec -t aegis-valkey valkey-cli BGSAVE

# Wait until LASTSAVE timestamp advances
do {
  Start-Sleep -Seconds 1
  $after = docker exec -t aegis-valkey valkey-cli LASTSAVE
} while ($after -eq $before)

$ts = Get-Date -Format "yyyyMMdd-HHmmss"
docker cp aegis-valkey:/data/dump.rdb "backups/valkey-$ts.rdb"
```

### 2.2 Enable AOF + RDB (Optional Hardening)

If stronger durability is required across sudden power loss, run Valkey with append-only logging enabled (`--appendonly yes --save 60 1`) or set it live:

```powershell
docker exec -t aegis-valkey valkey-cli CONFIG SET appendonly yes
docker exec -t aegis-valkey valkey-cli CONFIG REWRITE
```

### 2.3 Restore Valkey from `dump.rdb`

1. Stop `aegis-valkey` so it does not overwrite `/data/dump.rdb` on shutdown:
   ```powershell
   docker compose -f infra/docker-compose.yml stop valkey
   ```
2. Copy the backup RDB into the `valkey_data` volume using a temporary container:
   ```powershell
   $rdb = (Resolve-Path "backups\valkey-YYYYMMDD-HHMMSS.rdb").Path
   docker run --rm -v infra_valkey_data:/data -v "${rdb}:/backup.rdb:ro" alpine sh -c "cp /backup.rdb /data/dump.rdb && chown 999:999 /data/dump.rdb"
   ```
   *(If your Compose project name differs from `infra`, check `docker volume ls` for the exact `*_valkey_data` volume name.)*
3. Start Valkey and verify health:
   ```powershell
   docker compose -f infra/docker-compose.yml start valkey
   docker exec -t aegis-valkey valkey-cli ping
   docker exec -t aegis-valkey valkey-cli DBSIZE
   ```

---

## 3. Secret & JWT Rotation

Backend configuration (`backend/config.py`) reads `AEGIS_JWT_SECRET` (or `JWT_SECRET`), `AEGIS_ENV`, `DATABASE_URL`, and `VALKEY_URL`. When `AEGIS_ENV=production`, startup explicitly rejects `DEV_ONLY_JWT_SECRET_FALLBACK`.

### 3.1 Generate a New 256-bit JWT Secret

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 3.2 Rotate `AEGIS_JWT_SECRET`

1. Update `AEGIS_JWT_SECRET` in `infra/.env` (or your process environment / secret manager). **Never commit `infra/.env` to Git.**
2. Restart the backend API process (`uvicorn backend.main:app ...`).
3. **Operational Impact**:
   - Rotating `AEGIS_JWT_SECRET` immediately invalidates all previously issued HS256 JWTs (`jwt_expires_seconds` defaults to `3600`s).
   - Operators and responders must re-authenticate / re-pair (`backend/pairing.py`) after rotation.
   - Schedule rotation during a low-activity window or pre-notify connected responders.

### 3.3 Rotate Database, Valkey, and VAPID Credentials

- **PostgreSQL password**: Update the role password in Postgres (`ALTER USER aegis WITH PASSWORD '...';`), then update `POSTGRES_PASSWORD` and `DATABASE_URL` in `infra/.env` and restart the backend.
- **VAPID Web Push keys**: Regenerate with `vapid --gen` (or `pywebpush`), update `VAPID_PUBLIC_KEY` and `VAPID_PRIVATE_KEY` in `infra/.env`, and restart the backend. Existing responder PWA push subscriptions will re-subscribe on next app load.

---

## 4. `mkcert` LAN HTTPS Setup & Troubleshooting

Mobile browsers (`responder-pwa` and phone camera ingest) require a **secure context (HTTPS)** for `navigator.mediaDevices.getUserMedia` and Service Worker push notifications over a LAN IP.

### 4.1 Generate Trusted LAN Certificates

1. Find your Windows host LAN IPv4 address:
   ```powershell
   Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -notmatch "Loopback|vEthernet" -and $_.IPAddress -notlike "169.254.*" } | Select-Object InterfaceAlias, IPAddress
   ```
2. Install the local `mkcert` Root CA and issue a cert covering `localhost`, `127.0.0.1`, and your LAN IP:
   ```powershell
   mkcert -install
   New-Item -ItemType Directory -Force -Path certs
   mkcert -cert-file certs/lan-cert.pem -key-file certs/lan-key.pem localhost 127.0.0.1 <YOUR_WINDOWS_LAN_IP>
   ```
3. Verify `infra/.env` points to:
   ```dotenv
   TLS_CERT_PATH=./certs/lan-cert.pem
   TLS_KEY_PATH=./certs/lan-key.pem
   ```

### 4.2 Trust the Root CA on Mobile Devices

1. Locate the `mkcert` Root CA file:
   ```powershell
   mkcert -CAROOT
   ```
2. Copy `rootCA.pem` (do **not** copy `rootCA-key.pem`) to the phone via USB or local transfer:
   - **Android**: Settings → Security → Encryption & credentials → Install a certificate → CA certificate.
   - **iOS**: Install profile → Settings → General → About → Certificate Trust Settings → Enable full trust.

### 4.3 Troubleshooting LAN HTTPS

| Symptom | Likely Cause | Resolution |
| :--- | :--- | :--- |
| `NET::ERR_CERT_AUTHORITY_INVALID` on phone | `rootCA.pem` not installed/trusted on mobile OS | Install `rootCA.pem` from `mkcert -CAROOT` on the phone and restart browser. |
| `NET::ERR_CERT_COMMON_NAME_INVALID` | Windows DHCP assigned a new LAN IP not in cert SANs | Re-run `mkcert -cert-file certs/lan-cert.pem -key-file certs/lan-key.pem ... <NEW_LAN_IP>` and restart backend/edge TLS listener. |
| Phone times out reaching `https://<LAN_IP>:8000` | Windows Defender Firewall blocking inbound TCP port | Allow inbound TCP on the private LAN profile (`New-NetFirewallRule -DisplayName "Aegis LAN HTTPS" -Direction Inbound -Protocol TCP -LocalPort 8000,8889 -Action Allow -Profile Private`). |
| `getUserMedia` blocked despite HTTPS | Accessing via HTTP or untrusted self-signed cert | Ensure URL uses `https://` and green/valid lock icon is present. |

---

## 5. Windows `CAP_DSHOW` USB Webcam Troubleshooting

`edge/camera_adapters/usb.py` (`USBCameraAdapter`) selects `cv2.CAP_DSHOW` (DirectShow) on Windows (`sys.platform.startswith("win")`).

### 5.1 Common Failure Modes & Fixes

1. **`Unable to open USB camera device <index>`**:
   - **Another app holds an exclusive lock**: Close Microsoft Teams, Zoom, OBS, or Windows Camera app, then restart `/edge`.
   - **Wrong `device_index`**: Probe indices `0`, `1`, `2` in RAM without writing to disk:
     ```powershell
     python -c "import cv2; print([(i, cv2.VideoCapture(i, cv2.CAP_DSHOW).isOpened()) for i in range(4)])"
     ```
     Update `EDGE_CAMERA_SOURCE` in `infra/.env` to the working index.
   - **Running `/edge` inside Docker/WSL2**: WSL2 does not expose USB UVC webcams natively. Always run `/edge` and `mediamtx.exe` natively on Windows.
2. **Windows Camera Privacy Permissions**:
   - Open **Windows Settings → Privacy & security → Camera** and ensure both **Camera access** and **Let desktop apps access your camera** are **On**.
3. **High Latency / Dropped Frames Across Multiple USB Cameras**:
   - Plug multiple USB webcams into **separate USB root controllers** (avoid unpowered USB hubs that saturate a single host controller's bandwidth).
   - Keep `EDGE_TARGET_FPS=8` (or lower) to stay within CPU inference budget.
4. **Transient Disconnects**:
   - `USBCameraAdapter` uses exponential reconnect backoff (`reconnect_backoff_s=0.5` up to `max_reconnect_backoff_s=8.0`). Check `adapter.health()` for `status="DEGRADED"` or `last_error` if a cable is loose.

---

## 6. OSRM MLD Rebuild (`foot.lua`)

`aegis-osrm` runs `osrm-routed --algorithm mld /data/region-latest.osrm` using pedestrian routing (`foot.lua`). Rebuild whenever you update the `.osm.pbf` extract or change `OSRM_MAP_FILE`.

### 6.1 Rebuild Steps

```powershell
# 1. Stop OSRM container so read-only mount can be refreshed cleanly
docker compose -f infra/docker-compose.yml stop osrm

# 2. Extract, partition, and customize for Multi-Level Dijkstra (MLD)
docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-extract -p /opt/foot.lua /data/region-latest.osm.pbf
docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-partition /data/region-latest.osrm
docker run --rm -t -v "${PWD}/infra/osrm-data:/data" osrm/osrm-backend osrm-customize /data/region-latest.osrm

# 3. Start OSRM
docker compose -f infra/docker-compose.yml start osrm
```

### 6.2 Verify OSRM Health

Query a short pedestrian route within your map bounds:

```powershell
Invoke-RestMethod "http://localhost:5000/route/v1/foot/77.2090,28.6139;77.2110,28.6150?overview=false"
```

Confirm `"code": "Ok"` and non-zero `distance` / `duration`.

---

## 7. MediaMTX `record: no` Verification

Aegis Crowd Safety enforces a strict **zero disk persistence** privacy invariant (`docs/privacy.md`): video frames must stay strictly in RAM and never be written to disk.

### 7.1 Configuration Check

Inspect `infra/mediamtx.yml` and confirm both `hls: no` and `paths.all_others.record: no`:

```powershell
Select-String -Path infra/mediamtx.yml -Pattern "record:|hls:"
```

Expected output:
```text
infra/mediamtx.yml:16:hls: no
infra/mediamtx.yml:19:  all_others:
infra/mediamtx.yml:20:    record: no
```

### 7.2 Runtime Verification

1. Launch MediaMTX natively on Windows:
   ```powershell
   .\mediamtx.exe infra/mediamtx.yml
   ```
2. While streams are active, verify no recording directory or `.mp4`/`.ts`/`.fmp4` files are created in the working directory or `recordings/`:
   ```powershell
   Get-ChildItem -Recurse -Include *.mp4,*.ts,*.m3u8,*.fmp4 -ErrorAction SilentlyContinue
   ```
   Expected result: **zero files**.
3. If `record: yes` or `recordPath` is ever found in `infra/mediamtx.yml`, treat it as a **P0 privacy regression**, revert to `record: no`, restart `mediamtx.exe`, and purge any recorded segments immediately.
