$ErrorActionPreference = 'Stop'
$root = 'D:\AI\Assistant'
function Get-AssistantHealth($Url) {
    try { Invoke-RestMethod $Url -TimeoutSec 6 -NoProxy }
    catch { return $null }
}
$gateway = Get-AssistantHealth 'http://127.0.0.1:18789/readyz'
$tailnet = Get-AssistantHealth 'https://pc.example.invalid:9446/healthz'
$router = Get-AssistantHealth 'http://127.0.0.1:18791/health'
$awac = Get-AssistantHealth 'http://127.0.0.1:11434/api/ps'
$desktop = Get-Process openskydive -ErrorAction SilentlyContinue |
    Where-Object Path -EQ "$root\openSkydive\openskydive.exe"
$connected = $false
if ($desktop -and (Test-Path "$root\desktop\mcp.json")) {
    $port = (Get-Content "$root\desktop\mcp.json" -Raw | ConvertFrom-Json).port
    $connected = [bool](Get-NetTCPConnection -State Listen -LocalPort $port -LocalAddress 127.0.0.1 -ErrorAction SilentlyContinue |
        Where-Object OwningProcess -In $desktop.Id)
}
[ordered]@{
    time = Get-Date -Format o
    gatewayReady = [bool]$gateway.ready
    tailnetLive = [bool]$tailnet.ok
    router = $router.status
    resident = @($awac.models | Select-Object name,context_length,residency_epoch)
    desktopListener = $connected
} | ConvertTo-Json -Depth 4
if (!$gateway.ready -or !$tailnet.ok -or !$router.status -or !$awac.models -or !$connected) { exit 1 }
