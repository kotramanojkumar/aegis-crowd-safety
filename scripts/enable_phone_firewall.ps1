param(
    [Parameter(Mandatory = $true)]
    [string]$LanIp
)

$ErrorActionPreference = 'Stop'
$parsedIp = [System.Net.IPAddress]::Parse($LanIp)
if ($parsedIp.AddressFamily -ne [System.Net.Sockets.AddressFamily]::InterNetwork) {
    throw 'LanIp must be an IPv4 address.'
}

$pythonPath = (Resolve-Path (Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe')).Path
$ruleName = 'Aegis phone camera TCP 8765'
Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
New-NetFirewallRule `
    -DisplayName $ruleName `
    -Description 'Allow Aegis phone camera access from the local subnet on TCP 8765.' `
    -Direction Inbound `
    -Action Allow `
    -Protocol TCP `
    -LocalPort 8765 `
    -LocalAddress $LanIp `
    -RemoteAddress LocalSubnet `
    -Profile Any `
    -Program $pythonPath | Out-Null

Write-Output "Enabled Aegis phone access on $LanIp`:8765 from the local subnet."
