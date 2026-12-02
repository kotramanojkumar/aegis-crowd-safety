# Open Windows Firewall ports 8000 (backend) and 5173 (frontend) on Private networks for LAN phone pairing.
# Run as Administrator: powershell -ExecutionPolicy Bypass -File .\scripts\open_firewall.ps1
$ErrorActionPreference = "Stop"

foreach ($port in @(8000, 5173)) {
    $ruleName = "CrowdSafety TCP $port (Private)"
    Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    New-NetFirewallRule `
        -DisplayName $ruleName `
        -Description "Allow CrowdSafety LAN access on TCP $port for Private networks." `
        -Direction Inbound `
        -Action Allow `
        -Protocol TCP `
        -LocalPort $port `
        -RemoteAddress LocalSubnet `
        -Profile Private | Out-Null
    Write-Output "Opened TCP $port on Private profile ($ruleName)."
}
