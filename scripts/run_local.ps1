$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path "$root\frontend\dist\index.html")) {
    Write-Host "Building unified frontend bundle..." -ForegroundColor Yellow
    Push-Location "$root\frontend"
    npm.cmd run build
    Pop-Location
}

$env:PYTHONPATH = $root
$uvicornArgs = @("-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000")

if ($env:CS_HTTPS -eq "1" -and (Test-Path "$root\certs\aegis.pem") -and (Test-Path "$root\certs\aegis-key.pem")) {
    $uvicornArgs += @("--ssl-certfile", "$root\certs\aegis.pem", "--ssl-keyfile", "$root\certs\aegis-key.pem")
    $scheme = "https"
} else {
    $scheme = "http"
}

Write-Host "Starting unified CrowdSafety server at ${scheme}://localhost:8000 ..." -ForegroundColor Green
Write-Host "  Dashboard: ${scheme}://localhost:8000"
Write-Host "  Debug:     ${scheme}://localhost:8000/debug"
Write-Host "  API Docs:  ${scheme}://localhost:8000/docs"
& "$root\.venv\Scripts\python.exe" @uvicornArgs
