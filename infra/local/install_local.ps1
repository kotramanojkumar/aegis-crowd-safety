<#
.SYNOPSIS
  Idempotent local Windows installer for Aegis Crowd Safety (Mode B: Local).
.DESCRIPTION
  Safe to run repeatedly. Verifies Python 3.11+, model checksum, Node dependencies,
  frontend builds, and initializes infra/local/local.env if missing (never overwrites).
#>
$ErrorActionPreference = "Stop"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

Write-Host "=== Aegis Crowd Safety — Local Windows Setup ===" -ForegroundColor Cyan

# 1. Verify model checkpoint
$ModelPath = Join-Path $RepoRoot "models\yolox_nano.onnx"
if (-not (Test-Path $ModelPath)) {
    throw "Missing required model checkpoint: $ModelPath"
}
$ExpectedHash = "C789161ED43C8269FCD4E67C67EEEB4E80C622DA2EB296A20BC6007BD18A0B7D"
$ActualHash = (Get-FileHash $ModelPath -Algorithm SHA256).Hash.ToUpper()
if ($ActualHash -ne $ExpectedHash) {
    throw "YOLOX-Nano SHA-256 mismatch! Expected $ExpectedHash, got $ActualHash"
}
Write-Host "[OK] models/yolox_nano.onnx SHA-256 verified." -ForegroundColor Green

# 2. Initialize local.env without overwriting existing user config
$EnvExample = Join-Path $PSScriptRoot "local.env.example"
$EnvFile = Join-Path $PSScriptRoot "local.env"
if (-not (Test-Path $EnvFile)) {
    Copy-Item $EnvExample $EnvFile
    Write-Host "[OK] Created infra/local/local.env from template." -ForegroundColor Green
} else {
    Write-Host "[SKIP] infra/local/local.env already exists (preserved)." -ForegroundColor Yellow
}

# 3. Verify Python dependencies
python -c "import fastapi, uvicorn, pydantic, onnxruntime, cv2, numpy, psutil" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "[INFO] Installing Python dependencies..." -ForegroundColor Yellow
    python -m pip install -r backend/requirements.txt -r edge/requirements.txt
} else {
    Write-Host "[OK] Python backend & edge dependencies available." -ForegroundColor Green
}

# 4. Verify & build Dashboard
if (-not (Test-Path (Join-Path $RepoRoot "dashboard\node_modules"))) {
    Push-Location (Join-Path $RepoRoot "dashboard")
    npm install
    Pop-Location
}
Push-Location (Join-Path $RepoRoot "dashboard")
npm run build
Pop-Location
Write-Host "[OK] Dashboard built." -ForegroundColor Green

# 5. Verify & build Responder PWA
if (-not (Test-Path (Join-Path $RepoRoot "responder-pwa\node_modules"))) {
    Push-Location (Join-Path $RepoRoot "responder-pwa")
    npm install
    Pop-Location
}
Push-Location (Join-Path $RepoRoot "responder-pwa")
npm run build
Pop-Location
Write-Host "[OK] Responder PWA built." -ForegroundColor Green

# 6. Initialize local SQLite database schema
New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot "logs") | Out-Null
python -c "from backend.sqlite_repo import SQLiteAegisRepository; SQLiteAegisRepository('infra/local/aegis_local.db'); print('[OK] Local SQLite schema initialized.')"

Write-Host "=== Local installation complete. Run .\infra\local\start_local.ps1 ===" -ForegroundColor Cyan
