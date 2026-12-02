$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

Write-Host "Starting CrowdSafety Backend (http://0.0.0.0:8000)..." -ForegroundColor Green
$env:PYTHONPATH = $root
Start-Process -FilePath "$root\.venv\Scripts\python.exe" -ArgumentList "-m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000" -WorkingDirectory $root

Write-Host "Starting CrowdSafety Frontend (http://localhost:5173)..." -ForegroundColor Green
Start-Process -FilePath "npm.cmd" -ArgumentList "run dev" -WorkingDirectory "$root\frontend"

Write-Host ""
Write-Host "CrowdSafety is starting!" -ForegroundColor Cyan
Write-Host "  Dashboard: http://localhost:5173"
Write-Host "  Debug:     http://localhost:5173/debug"
Write-Host "  API Docs:  http://127.0.0.1:8000/docs"
