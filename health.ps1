param([switch]$Monitor)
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
$report = [ordered]@{
    time = Get-Date -Format o
    gatewayReady = [bool]$gateway.ready
    tailnetLive = [bool]$tailnet.ok
    router = $router.status
    resident = @($awac.models | Select-Object name,context_length,residency_epoch)
    desktopListener = $connected
}
if ($Monitor) {
    # The desktop overlay is started on demand. An absent app is not an outage.
    $failed = @(
        if (!$gateway.ready) { 'OpenClaw' }
        if (!$tailnet.ok) { 'Tailscale Serve' }
        if (!$router.status) { 'Inference router' }
        if (!$awac) { 'AWAC' }
        if ($desktop -and !$connected) { 'Desktop bridge' }
    ) -join ', '
    $file = "$root\logs\health.json"
    $last = if (Test-Path $file) { Get-Content $file -Raw | ConvertFrom-Json }
    $report.failed = $failed
    $report | ConvertTo-Json -Depth 4 | Set-Content "$file.tmp"
    Move-Item -LiteralPath "$file.tmp" -Destination $file -Force
    if ($failed -ne [string]$last.failed) {
        Add-Type -AssemblyName System.Windows.Forms
        $icon = [System.Windows.Forms.NotifyIcon]::new()
        try {
            $icon.Icon = [System.Drawing.SystemIcons]::Information
            $icon.Visible = $true
            $message = if ($failed) { "Unavailable components — $failed" } else { 'Assistant services recovered.' }
            $icon.ShowBalloonTip(7000, 'Local assistant', $message, [System.Windows.Forms.ToolTipIcon]::Info)
            Start-Sleep -Seconds 8
        } finally { $icon.Dispose() }
    }
    exit 0
}
$report | ConvertTo-Json -Depth 4
if (!$gateway.ready -or !$tailnet.ok -or !$router.status -or !$awac.models -or !$connected) { exit 1 }
