<#
.SYNOPSIS
  Starts Aegis Crowd Safety locally on Windows (Backend + Dashboard + Responder PWA).
#>
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$LogsDir = Join-Path $PSScriptRoot "logs"
$PidFile = Join-Path $PSScriptRoot "local.pids.json"
$EnvFile = Join-Path $PSScriptRoot "local.env"
New-Item -ItemType Directory -Force -Path $LogsDir | Out-Null

if (Test-Path $EnvFile) {
    Get-Content $EnvFile | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line.Split("=", 2)
            [Environment]::SetEnvironmentVariable($parts[0].Trim(), $parts[1].Trim(), "Process")
        }
    }
}

$pids = @{}

Write-Host "[1/3] Starting FastAPI Backend (http://127.0.0.1:8000)..." -ForegroundColor Cyan
$beProc = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $RepoRoot `
    -RedirectStandardOutput (Join-Path $LogsDir "backend.out.log") `
    -RedirectStandardError (Join-Path $LogsDir "backend.err.log") `
    -PassThru -WindowStyle Hidden
$pids["backend"] = $beProc.Id

Write-Host "[2/3] Starting Operator Dashboard (http://127.0.0.1:5173)..." -ForegroundColor Cyan
$dashProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev", "--", "--host", "127.0.0.1", "--port", "5173" `
    -WorkingDirectory (Join-Path $RepoRoot "dashboard") `
    -RedirectStandardOutput (Join-Path $LogsDir "dashboard.out.log") `
    -RedirectStandardError (Join-Path $LogsDir "dashboard.err.log") `
    -PassThru -WindowStyle Hidden
$pids["dashboard"] = $dashProc.Id

Write-Host "[3/3] Starting Responder PWA (http://127.0.0.1:5174)..." -ForegroundColor Cyan
$pwaProc = Start-Process -FilePath "npm.cmd" `
    -ArgumentList "run", "dev", "--", "--host", "127.0.0.1", "--port", "5174" `
    -WorkingDirectory (Join-Path $RepoRoot "responder-pwa") `
    -RedirectStandardOutput (Join-Path $LogsDir "pwa.out.log") `
    -RedirectStandardError (Join-Path $LogsDir "pwa.err.log") `
    -PassThru -WindowStyle Hidden
$pids["pwa"] = $pwaProc.Id

$pids | ConvertTo-Json | Set-Content $PidFile -Encoding UTF8

# Wait for backend /health
$healthy = $false
for ($i = 0; $i -lt 20; $i++) {
    try {
        $resp = Invoke-RestMethod -Uri "http://127.0.0.1:8000/health" -TimeoutSec 2
        if ($resp.status -eq "ok") {
            $healthy = $true
            break
        }
    } catch {
        Start-Sleep -Milliseconds 500
    }
}

if ($healthy) {
    $ready = Invoke-RestMethod -Uri "http://127.0.0.1:8000/ready" -TimeoutSec 2
    Write-Host "[OK] Backend healthy (mode=$($ready.deployment_mode), db=$($ready.database_backend))" -ForegroundColor Green
} else {
    Write-Host "[WARN] Backend did not respond to /health within 10s. Check infra/local/logs/backend.err.log" -ForegroundColor Yellow
}

Write-Host "Dashboard:     http://127.0.0.1:5173" -ForegroundColor White
Write-Host "Responder PWA: http://127.0.0.1:5174" -ForegroundColor White
Write-Host "Backend API:   http://127.0.0.1:8000/health" -ForegroundColor White
