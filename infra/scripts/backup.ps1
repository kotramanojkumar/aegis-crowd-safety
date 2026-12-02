param(
    [string]$BackupDir = ".\backups"
)

$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"

if (Test-Path ".\data\crowdsafety.sqlite3") {
    Copy-Item ".\data\crowdsafety.sqlite3" (Join-Path $BackupDir "crowdsafety-$stamp.sqlite3")
    Write-Output "Backed up SQLite DB to $BackupDir\crowdsafety-$stamp.sqlite3"
} else {
    Write-Output "No local SQLite DB found at .\data\crowdsafety.sqlite3"
}
