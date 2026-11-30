<#
.SYNOPSIS
  Stops locally started Aegis Crowd Safety processes cleanly.
#>
$PidFile = Join-Path $PSScriptRoot "local.pids.json"
if (-not (Test-Path $PidFile)) {
    Write-Host "[INFO] No local.pids.json found; nothing to stop." -ForegroundColor Yellow
    exit 0
}

$pids = Get-Content $PidFile -Raw | ConvertFrom-Json
foreach ($prop in $pids.PSObject.Properties) {
    $name = $prop.Name
    $procId = [int]$prop.Value
    $proc = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if ($proc) {
        Stop-Process -Id $procId -Force -ErrorAction SilentlyContinue
        Write-Host "[OK] Stopped $name (PID $procId)." -ForegroundColor Green
    } else {
        Write-Host "[SKIP] $name (PID $procId) already exited." -ForegroundColor Gray
    }
}
Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
